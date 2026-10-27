"""Écoute de la consultation en direct (étape 13.1b) : l'audio arrive par paquets PENDANT la consultation, il est
transcrit au fil de l'eau et effacé dès qu'il l'est.

Le navigateur fait UN enregistrement continu (WebM/Opus ; MP4/AAC sur iPhone, 18.7b) et en envoie un paquet toutes
les ~30 s. Seul le premier paquet d'un enregistrement porte l'en-tête : le serveur le garde et le remet devant chaque
nouveau morceau.
Un morceau ne se décode sans perte qu'à partir du début d'un « Cluster » (essai du 18/10 : coupé ailleurs, jusqu'à un
Cluster entier d'audio perdu) : on ne décode que des Clusters complets, le dernier attend le paquet suivant, quelle
que soit la façon dont le navigateur découpe ses envois. Puis on ne transcrit que jusqu'au DERNIER SILENCE : jamais
de mot coupé en deux ni de texte en double ; la suite (déjà décodée) attend le tour suivant.

Rien n'est perdu si l'enregistrement s'arrête : chaque paquet reçu reste en base (chiffré) jusqu'à ce que sa
transcription soit enregistrée, dans la même transaction. Un tour à la fois par consultation (`verrou`).
"""

import io
import logging
import threading
import time
import uuid
from contextlib import contextmanager, suppress
from itertools import pairwise

import numpy as np
import redis
from sqlalchemy.orm import Session

from app import llm
from app.config import get_settings
from app.i18n import ErreurApi
from app.models import Consultation, Doctor, FluxAudio, PaquetAudio, utcnow
from app.security import redis_client

log = logging.getLogger("medscribe.flux")

TAUX = 16000  # échantillons par seconde de l'audio décodé (celui de Whisper)
EBML = b"\x1a\x45\xdf\xa3"  # début de tout fichier WebM
CLUSTER = b"\x1f\x43\xb6\x75"
TIMECODE = 0xE7  # premier élément d'un Cluster
SILENCE_FIN = int(0.6 * TAUX)  # audio qui finit par au moins ce silence : tout se transcrit
RESTE_MAX = 90 * TAUX  # parole continue sans le moindre silence : on coupe quand même
# Langue de chaque passage (13.1f1e1), réglages choisis sur 1 096 VRAIS passages du serveur (vrai son des 8 scénarios,
# heure en hébreu comprise) : 1 094 justes. Une seule détection sûre ne suffit pas : `base` est parfois sûr à 99 %
# qu'un passage d'hébreu de 2 à 3 s est de l'arabe (avec UN passage : l'arabe ajouté, 56 passages sur 715 faux).
SEUIL_SURE = 0.9  # en dessous (parmi les langues possibles) : le passage prend la langue de celui d'avant
SEUIL_ENTENDUE = 0.9  # langue non attendue mais reconnue aussi sûrement…
DUREE_ENTENDUE = 3 * TAUX  # …sur un passage d'au moins 3 s (aucune fausse détection sûre mesurée au-delà)…
FOIS_ENTENDUE = 2  # …et deux fois : possible pour le reste de la consultation
JOINT = int(0.3 * TAUX)  # silence entre les passages d'une même langue transcrits ensemble
PAQUET_MAX = 400  # numéros de paquet d'un enregistrement (400 × 30 s ≈ 3 h 20)
SEGMENT_MAX = 50  # enregistreurs d'une même consultation (reprises après une coupure, 13.1c)
DUREE_PAQUET_MAX_MS = 10 * 60 * 1000  # durée annoncée d'un paquet (~30 s d'habitude) : au-delà, valeur absurde

# Étape 14.3c : audio d'une écoute coupée et jamais reprise, effacé après ce délai sans paquet ni reprise (une fois
# tout transcrit) ; une consultation interrompue se reprend en général le jour même.
ABANDON_JOURS = 7
MANQUANT = "serveur.direct_passage_manquant"
ILLISIBLE = "serveur.direct_passage_illisible"


# ---------- WebM ----------

def debuts_de_cluster(octets: bytes) -> list[int]:
    """Positions des Clusters : l'identifiant, une taille EBML valide (connue, ou « inconnue » comme Chrome en direct)
    puis le Timecode. Les 4 octets de l'identifiant seuls peuvent apparaître par hasard dans l'audio compressé."""
    positions, i = [], octets.find(CLUSTER)
    while i != -1:
        taille = i + len(CLUSTER)
        if taille < len(octets) and octets[taille]:
            longueur = 9 - octets[taille].bit_length()  # nombre EBML : autant d'octets que de zéros en tête + 1
            if taille + longueur < len(octets) and octets[taille + longueur] == TIMECODE:
                positions.append(i)
        i = octets.find(CLUSTER, i + 1)
    return positions


def en_tete(premier_paquet: bytes) -> bytes | None:
    """En-tête (WebM : tout ce qui précède le premier Cluster ; MP4 : `ftyp` + `moov`, avant le premier fragment) ;
    None si ce n'est pas le début d'un enregistrement."""
    if premier_paquet.startswith(EBML):
        debuts = debuts_de_cluster(premier_paquet)
        return premier_paquet[:debuts[0]] if debuts else None
    if est_mp4(premier_paquet):
        debuts = debuts_de_fragment(premier_paquet)
        tete = premier_paquet[:debuts[0]] if debuts else b""
        return tete if MOOV in {type_ for _, type_ in _boites(tete)} else None
    return None


# ---------- MP4 fragmenté (Safari d'iPhone, étape 18.7b) ----------
# Safari avant 18.4 n'enregistre pas en WebM mais en MP4/AAC : avec un envoi toutes les secondes, `ftyp` + `moov`
# (l'en-tête) puis un fragment par seconde (`moof` + `mdat`). Même principe que les Clusters : l'en-tête est remis
# devant des fragments complets. Les boîtes se lisent l'une après l'autre (taille puis type) : un « moof » apparu par
# hasard dans l'audio n'est jamais pris pour un fragment, contrairement aux Clusters qu'il faut chercher.

FTYP, MOOV, MOOF = b"ftyp", b"moov", b"moof"


def est_mp4(octets: bytes) -> bool:
    return octets[4:8] == FTYP


def _boites(octets: bytes):
    """(position, type) des boîtes de premier niveau, depuis le début ; s'arrête à une boîte dont les 8 premiers
    octets manquent ou dont la taille est impossible (la dernière, coupée par l'envoi, est quand même donnée)."""
    i = 0
    while i + 8 <= len(octets):
        taille, type_ = int.from_bytes(octets[i:i + 4], "big"), octets[i + 4:i + 8]
        if taille == 1:  # taille sur 8 octets
            if i + 16 > len(octets):
                yield i, type_  # sa taille n'est pas encore arrivée
                return
            taille = int.from_bytes(octets[i + 8:i + 16], "big")
        if 0 < taille < 8:
            return  # impossible : pas une boîte
        yield i, type_
        if not taille:  # 0 = « jusqu'à la fin du fichier » : rien après
            return
        i += taille


def debuts_de_fragment(octets: bytes) -> list[int]:
    """Positions des fragments (boîtes `moof`) ; `octets` commence au début d'une boîte."""
    return [i for i, type_ in _boites(octets) if type_ == MOOF]


def debuts_de_morceaux(tete: bytes | None, octets: bytes) -> list[int]:
    """Où l'audio qui suit cet en-tête peut se couper sans perte : fragments en MP4, Clusters en WebM."""
    return debuts_de_fragment(octets) if tete and est_mp4(tete) else debuts_de_cluster(octets)


def _decoder(octets: bytes) -> np.ndarray:
    """WebM ou MP4 → audio 16 kHz mono (float32), par la même bibliothèque que Whisper (PyAV)."""
    from faster_whisper.audio import decode_audio

    return decode_audio(io.BytesIO(octets), sampling_rate=TAUX)


def _decoder_sans_perte(tete: bytes, octets: bytes, alertes: set[str]) -> np.ndarray:
    """Un passage abîmé ne fait perdre que ses propres Clusters, jamais le reste du paquet."""
    try:
        return _decoder(tete + octets)
    except Exception:
        log.warning("Audio illisible : décodage Cluster par Cluster.")
    bornes = sorted({0, *debuts_de_morceaux(tete, octets), len(octets)})
    morceaux = []
    for a, b in pairwise(bornes):
        try:
            morceaux.append(_decoder(tete + octets[a:b]))
        except Exception:
            alertes.add(ILLISIBLE)
    return np.concatenate(morceaux) if morceaux else np.zeros(0, np.float32)


# ---------- Silences ----------

def _paroles(audio: np.ndarray) -> list[tuple[int, int]]:
    """Passages de parole (VAD Silero fourni avec faster-whisper), en échantillons."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    options = VadOptions(min_silence_duration_ms=500, speech_pad_ms=200)
    return [(p["start"], p["end"]) for p in get_speech_timestamps(audio, options)]


def point_de_coupe(paroles: list[tuple[int, int]], n: int, fin: bool) -> int:
    """Jusqu'où transcrire `n` échantillons sans couper un mot : tout si l'audio finit par un silence (ou si c'est la
    fin), sinon jusqu'au milieu du dernier silence ; 0 = attendre la suite."""
    if fin or not paroles or n - paroles[-1][1] >= SILENCE_FIN:
        return n
    if len(paroles) >= 2:
        return (paroles[-2][1] + paroles[-1][0]) // 2
    return n if n >= RESTE_MAX else 0


# ---------- Langues ----------

def langues_attendues(medecin, patient) -> list[str]:
    """Langues dans lesquelles la consultation peut se dérouler : celle des messages du patient, celle du médecin,
    l'hébreu (Israël). Une autre langue n'est retenue que si elle est entendue sûrement (`choisir_langues`)."""
    return list(dict.fromkeys(x for x in (patient.langue_messages, medecin.langue, "he") if x))


def choisir_langues(probas: list[dict[str, float]], durees: list[int], attendues: list[str], etat: dict) -> list[str]:
    """Langue de chaque passage, choisie parmi les langues possibles (jamais l'arabe pour un passage d'hébreu mal
    reconnu, 13.1f1c). `etat` (gardé sur `flux_audio`, mis à jour) : langues entendues sûrement, passages sûrs de
    celles qui ne le sont pas encore, langue du dernier passage, d'un paquet à l'autre."""
    entendues = list(etat.get("entendues", []))
    sures = dict(etat.get("sures", {}))
    derniere = etat.get("derniere")
    choix = []
    for p, duree in zip(probas, durees, strict=True):
        libre = max(p, key=p.get)
        if p[libre] >= SEUIL_ENTENDUE and duree >= DUREE_ENTENDUE and libre not in attendues + entendues:
            sures[libre] = sures.get(libre, 0) + 1
            if sures[libre] >= FOIS_ENTENDUE:
                entendues.append(libre)
                log.info("Langue entendue dans la consultation : %s.", libre)
        possibles = list(dict.fromkeys(attendues + entendues))
        langue = max(possibles, key=lambda x: p.get(x, 0))
        total = sum(p.get(x, 0) for x in possibles)
        if derniere and (not total or p.get(langue, 0) / total < SEUIL_SURE):
            langue = derniere  # « כן », « Да » : trop court pour être sûr, c'est la même personne qui continue
        choix.append(langue)
        derniere = langue
    etat.update(entendues=entendues, sures=sures, derniere=derniere)
    return choix


def transcrire_passage(audio: np.ndarray, paroles: list[tuple[int, int]], attendues: list[str], etat: dict) -> str:
    """La langue de chaque passage d'abord (petit modèle), puis UN appel de Whisper par langue, langue imposée : le
    morceau entier s'il n'y en a qu'une (cas courant), sinon les passages de chaque langue mis bout à bout, et chaque
    mot remis à la place de son passage (horaires de Whisper). Pas de parole : Whisper n'est pas appelé."""
    if not paroles:
        return ""
    langues = choisir_langues([llm.transcription.langues_probables(audio[a:b]) for a, b in paroles],
                              [b - a for a, b in paroles], attendues, etat)
    if len(set(langues)) == 1:
        return llm.transcription.transcrire_audio(audio, langues[0]).texte
    log.info("Morceau en plusieurs langues (%s) : un appel par langue.", ", ".join(dict.fromkeys(langues)))
    textes: list[list[str]] = [[] for _ in paroles]
    joint = np.zeros(JOINT, np.float32)
    for langue in dict.fromkeys(langues):
        lesquels = [i for i, x in enumerate(langues) if x == langue]
        morceaux, places, debut = [], [], 0  # places : (début, fin) de chaque passage dans l'audio mis bout à bout
        for i in lesquels:
            a, b = paroles[i]
            morceaux += [audio[a:b], joint]
            places.append((debut, debut + b - a))
            debut += b - a + JOINT
        t = llm.transcription.transcrire_audio(np.concatenate(morceaux), langue, mots=True)
        for debut_s, fin_s, mot in t.mots:
            milieu = (debut_s + fin_s) / 2 * TAUX
            k = min(range(len(places)), key=lambda j: 0 if places[j][0] <= milieu < places[j][1]
                    else min(abs(milieu - places[j][0]), abs(milieu - places[j][1])))
            textes[lesquels[k]].append(mot)
    return " ".join(x for x in ("".join(m).strip() for m in textes) if x)


def _vers_octets(audio: np.ndarray) -> bytes | None:
    return np.clip(np.round(audio * 32768), -32768, 32767).astype("<i2").tobytes() if len(audio) else None


def _depuis_octets(octets: bytes | None) -> np.ndarray:
    return np.frombuffer(octets, "<i2").astype(np.float32) / 32768 if octets else np.zeros(0, np.float32)


# ---------- Réception ----------

def recevoir(db: Session, f: FluxAudio, segment: int, numero: int, contenu: bytes, duree_ms: int = 0) -> bool:
    """Range un paquet (chiffré). False si on l'a déjà (renvoi du navigateur) : il est ignoré, sa durée aussi."""
    if segment < f.segment or (segment == f.segment and numero < f.suivant):
        return False  # déjà transcrit (et effacé)
    if db.query(PaquetAudio.id).filter_by(flux_id=f.id, segment=segment, numero=numero).first():
        return False
    if numero == 0 and en_tete(contenu) is None:
        raise ErreurApi(422, "serveur.direct_paquet_invalide")
    max_mb = get_settings().flux_max_mb
    if f.octets_recus + len(contenu) > max_mb * 1024 * 1024:
        raise ErreurApi(413, "serveur.audio_trop_gros", max=max_mb)
    db.add(PaquetAudio(flux_id=f.id, segment=segment, numero=numero, contenu=contenu))
    f.octets_recus += len(contenu)
    f.duree_ms += duree_ms
    f.mis_a_jour = utcnow()
    return True


def signaler_manquants(db: Session, f: FluxAudio, segment: int, envoyes: int) -> None:
    """« Terminer » : le navigateur dit combien de paquets il a envoyés pour son dernier enregistreur. Un paquet perdu
    à la toute fin ne se verrait pas autrement (rien n'arrive après lui pour révéler le trou)."""
    if segment < f.segment:
        return
    deja = f.suivant if segment == f.segment else 0  # ceux-là sont transcrits (et effacés)
    recus = {n for (n,) in db.query(PaquetAudio.numero).filter_by(flux_id=f.id, segment=segment)}
    if any(n not in recus for n in range(deja, envoyes)):
        f.alertes = sorted(set(f.alertes or []) | {MANQUANT})


# ---------- Transcription ----------

_verrous: dict[int, threading.Lock] = {}
_verrous_garde = threading.Lock()

# Étape 14.3g : le verrou local ne vaut que pour UN processus ; un second worker (ou l'API) pourrait transcrire le
# même paquet en même temps. Un verrou Redis, partagé, s'y ajoute. Durée de vie bornée : un processus tué en plein
# tour ne bloque pas la consultation pour toujours (le tour le plus long, Whisper sur une heure, reste en dessous).
DUREE_VERROU_S = 20 * 60
ATTENTE_VERROU_S = 0.5
_LIBERER = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end"


def cle_verrou(cid: int) -> str:
    return f"verrou_flux:{cid}"


def _prendre_redis(cid: int, jeton: str, attendre: bool) -> bool | None:
    """True si le verrou partagé est à nous, False s'il est pris ailleurs. Redis injoignable : None, on passe (le
    verrou local reste), comme le limiteur."""
    while True:
        try:
            if redis_client.set(cle_verrou(cid), jeton, nx=True, ex=DUREE_VERROU_S):
                return True
        except redis.RedisError:
            log.warning("Verrou partagé indisponible (Redis) : verrou local seulement")
            return None
        if not attendre:
            return False
        time.sleep(ATTENTE_VERROU_S)


def _rendre_redis(cid: int, jeton: str) -> None:
    # Seulement s'il est encore à nous (expiré puis repris par un autre : on n'y touche pas). Redis absent : il expirera.
    with suppress(redis.RedisError):
        redis_client.eval(_LIBERER, 1, cle_verrou(cid), jeton)


@contextmanager
def verrou(cid: int, attendre: bool):
    """Un seul tour à la fois par consultation, tous processus confondus. Un paquet qui arrive pendant un tour
    n'attend pas (le paquet suivant ou la fin le reprendra) ; la fin, elle, attend : elle doit tout transcrire."""
    with _verrous_garde:
        v = _verrous.setdefault(cid, threading.Lock())
    pris = v.acquire(blocking=attendre)
    jeton = uuid.uuid4().hex
    if pris:
        partage = _prendre_redis(cid, jeton, attendre)
        if partage is False:
            v.release()
            pris = False
        if not partage:
            jeton = ""  # rien à rendre sur Redis
    try:
        yield pris
    finally:
        if pris:
            if jeton:
                _rendre_redis(cid, jeton)
            v.release()


def avancer(db: Session, c: Consultation) -> bool:
    """Transcrit tout ce qui peut l'être, un commit par tour : un échec de Whisper ne défait que le tour en cours, ses
    paquets restent pour le suivant. True quand l'enregistrement est terminé ET tout transcrit."""
    f = c.flux
    if get_settings().llm_backend == "stub":  # démo sans Whisper : rien à décoder, un texte fixe à la fin
        # Les paquets qui se suivent comptent comme transcrits (`segment` / `suivant`, comme `_tour`, reprise comprise) :
        # sinon `signaler_manquants` les croit perdus et la démo affiche « une partie manque » sur un enregistrement
        # complet (20.3).
        for segment, numero in sorted((p.segment, p.numero) for p in f.paquets):
            if segment > f.segment:
                f.segment, f.suivant = segment, 0
            if segment == f.segment and numero == f.suivant:
                f.suivant += 1
        f.paquets.clear()
        if f.termine:
            c.transcription = llm.TEXTE_DEMO_CONSULTATION
        db.commit()
        return f.termine
    while _tour(db, c, f):
        db.commit()
    return f.termine


def _garde_de_l_audio(db: Session, f: FluxAudio) -> bool:
    return bool(f.en_tete or f.octets or f.audio or db.query(PaquetAudio).filter(PaquetAudio.flux_id == f.id).count())


def purger_abandonnes(db: Session) -> int:
    """Étape 14.3c : écoutes en direct sans paquet ni reprise depuis ABANDON_JOURS. Comme « Terminer » pour l'audio :
    tout ce qui reste est transcrit (rien d'entendu n'est perdu), puis l'audio est effacé ; la consultation propose
    « Relancer la rédaction » à partir du texte. Whisper en échec : rien n'est effacé, nouvel essai la fois suivante.
    Renvoie le nombre de consultations dont l'audio a été effacé."""
    from datetime import UTC, datetime, timedelta

    from app import audit
    from app.i18n import t

    limite = datetime.now(UTC) - timedelta(days=ABANDON_JOURS)
    effaces = 0
    for f in db.query(FluxAudio).filter(FluxAudio.mis_a_jour < limite).all():
        c = f.consultation
        if c is None or not _garde_de_l_audio(db, f):
            continue
        with verrou(c.id, attendre=True):
            f.termine = True
            try:
                avancer(db, c)
            except Exception:  # Whisper indisponible : l'audio reste, on réessaiera
                db.rollback()
                log.warning("Écoute abandonnée %s : transcription impossible, audio gardé", c.id)
                continue
            db.query(PaquetAudio).filter(PaquetAudio.flux_id == f.id).delete()
            f.en_tete = f.octets = f.audio = None
            if c.status == "processing":
                c.status = "error"
            if c.status == "error":
                c.warnings = [t("serveur.direct_relancer")]
            audit.log(db, c.patient.doctor_id, "audio_efface", "consultation", c.id)
            db.commit()
            effaces += 1
    return effaces


def _tour(db: Session, c: Consultation, f: FluxAudio) -> bool:
    """Un tour : les paquets qui se suivent → Clusters complets décodés → transcrits jusqu'au dernier silence. Quand
    l'enregistreur est fini (« Terminer », ou un nouveau a démarré), tout ce qui reste est transcrit, trous compris.
    False s'il n'y avait rien à faire."""
    paquets = (db.query(PaquetAudio).filter(PaquetAudio.flux_id == f.id)
               .order_by(PaquetAudio.segment, PaquetAudio.numero).all())
    du_segment = [p for p in paquets if p.segment == f.segment]
    suivants = sorted({p.segment for p in paquets if p.segment > f.segment})
    fini = f.termine or bool(suivants)
    prendre = []
    for p in du_segment:
        if p.numero != f.suivant + len(prendre):
            break
        prendre.append(p)
    alertes = set(f.alertes or [])
    if fini and len(prendre) < len(du_segment):
        prendre = du_segment  # un paquet n'arrivera plus : on transcrit ce qui reste et on le signale
        alertes.add(MANQUANT)
    if not prendre and not (fini and (f.octets or f.audio)):
        if fini and suivants:
            f.segment, f.suivant, f.en_tete = suivants[0], 0, None
            return True
        return False

    octets = f.octets or b""
    for p in prendre:
        contenu = p.contenu
        if p.numero == 0:
            tete = en_tete(contenu)
            f.en_tete, contenu = tete, contenu[len(tete):]
        octets += contenu
        db.delete(p)
    if prendre:
        f.suivant = prendre[-1].numero + 1
    if fini:
        a_decoder, f.octets = octets, None
    else:
        debuts = debuts_de_morceaux(f.en_tete, octets)
        coupe = debuts[-1] if debuts else 0
        a_decoder, f.octets = octets[:coupe], octets[coupe:] or None

    nouveau = np.zeros(0, np.float32)
    if a_decoder and f.en_tete:
        nouveau = _decoder_sans_perte(f.en_tete, a_decoder, alertes)
    elif a_decoder:
        alertes.add(MANQUANT)  # le début de cet enregistrement (son en-tête) n'est jamais arrivé
    audio = np.concatenate([_depuis_octets(f.audio), nouveau])
    paroles = _paroles(audio) if len(audio) else []
    coupe = point_de_coupe(paroles, len(audio), fini)
    etat = dict(f.langues or {})
    texte = transcrire_passage(audio[:coupe], [(a, min(b, coupe)) for a, b in paroles if a < coupe],
                               langues_attendues(db.get(Doctor, c.patient.doctor_id), c.patient), etat)
    f.langues = etat or None
    if texte:
        c.transcription = f"{c.transcription} {texte}" if c.transcription else texte
    f.audio = _vers_octets(audio[coupe:])
    f.alertes = sorted(alertes) or None
    if fini and suivants:
        f.segment, f.suivant, f.en_tete = suivants[0], 0, None
    return True
