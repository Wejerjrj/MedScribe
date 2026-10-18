"""Écoute de la consultation en direct (étape 13.1b) : l'audio arrive par paquets PENDANT la consultation, il est
transcrit au fil de l'eau et effacé dès qu'il l'est.

Le navigateur fait UN enregistrement continu (WebM/Opus) et en envoie un paquet toutes les ~30 s. Seul le premier
paquet d'un enregistrement porte l'en-tête WebM : le serveur le garde et le remet devant chaque nouveau morceau.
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
from contextlib import contextmanager

import numpy as np
from sqlalchemy.orm import Session

from app import llm
from app.config import get_settings
from app.i18n import ErreurApi
from app.models import Consultation, FluxAudio, PaquetAudio, utcnow

log = logging.getLogger("medscribe.flux")

TAUX = 16000  # échantillons par seconde de l'audio décodé (celui de Whisper)
EBML = b"\x1a\x45\xdf\xa3"  # début de tout fichier WebM
CLUSTER = b"\x1f\x43\xb6\x75"
TIMECODE = 0xE7  # premier élément d'un Cluster
SILENCE_FIN = int(0.6 * TAUX)  # audio qui finit par au moins ce silence : tout se transcrit
RESTE_MAX = 90 * TAUX  # parole continue sans le moindre silence : on coupe quand même
SEUIL_LANGUE = 0.9  # en dessous : morceau qui mêle sans doute deux langues (13.1a), transcrit passage par passage
PAQUET_MAX = 400  # numéros de paquet d'un enregistrement (400 × 30 s ≈ 3 h 20)
SEGMENT_MAX = 50  # enregistreurs d'une même consultation (reprises après une coupure, 13.1c)
DUREE_PAQUET_MAX_MS = 10 * 60 * 1000  # durée annoncée d'un paquet (~30 s d'habitude) : au-delà, valeur absurde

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
    """En-tête WebM (tout ce qui précède le premier Cluster) ; None si ce n'est pas le début d'un enregistrement."""
    debuts = debuts_de_cluster(premier_paquet)
    return premier_paquet[:debuts[0]] if premier_paquet.startswith(EBML) and debuts else None


def _decoder(octets: bytes) -> np.ndarray:
    """WebM → audio 16 kHz mono (float32), par la même bibliothèque que Whisper (PyAV)."""
    from faster_whisper.audio import decode_audio

    return decode_audio(io.BytesIO(octets), sampling_rate=TAUX)


def _decoder_sans_perte(tete: bytes, octets: bytes, alertes: set[str]) -> np.ndarray:
    """Un passage abîmé ne fait perdre que ses propres Clusters, jamais le reste du paquet."""
    try:
        return _decoder(tete + octets)
    except Exception:
        log.warning("Audio illisible : décodage Cluster par Cluster.")
    bornes = sorted({0, *debuts_de_cluster(octets), len(octets)})
    morceaux = []
    for a, b in zip(bornes, bornes[1:], strict=False):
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


def transcrire_passage(audio: np.ndarray, paroles: list[tuple[int, int]]) -> str:
    """Langue détectée sur le morceau ; s'il en mêle sans doute deux, chaque passage est retranscrit seul (plus lent,
    seulement pour ces morceaux-là). Pas de parole : Whisper n'est pas appelé."""
    if not paroles:
        return ""
    t = llm.transcrire_audio(audio)
    if t.probabilite >= SEUIL_LANGUE or len(paroles) < 2:
        return t.texte
    log.info("Morceau qui mêle sans doute plusieurs langues (%.2f) : transcription passage par passage.",
             t.probabilite)
    return " ".join(x for x in (llm.transcrire_audio(audio[a:b]).texte for a, b in paroles) if x)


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


@contextmanager
def verrou(cid: int, attendre: bool):
    """Un seul tour à la fois par consultation. Un paquet qui arrive pendant un tour n'attend pas (le paquet suivant
    ou la fin le reprendra) ; la fin, elle, attend : elle doit tout transcrire. (Vaut pour un processus : en Docker,
    le worker n'exécute qu'une tâche à la fois.)"""
    with _verrous_garde:
        v = _verrous.setdefault(cid, threading.Lock())
    pris = v.acquire(blocking=attendre)
    try:
        yield pris
    finally:
        if pris:
            v.release()


def avancer(db: Session, c: Consultation) -> bool:
    """Transcrit tout ce qui peut l'être, un commit par tour : un échec de Whisper ne défait que le tour en cours, ses
    paquets restent pour le suivant. True quand l'enregistrement est terminé ET tout transcrit."""
    f = c.flux
    if get_settings().llm_backend == "stub":  # démo sans Whisper : rien à décoder, un texte fixe à la fin
        f.paquets.clear()
        if f.termine:
            c.transcription = llm.TEXTE_DEMO_CONSULTATION
        db.commit()
        return f.termine
    while _tour(db, c, f):
        db.commit()
    return f.termine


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
        debuts = debuts_de_cluster(octets)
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
    texte = transcrire_passage(audio[:coupe], [(a, min(b, coupe)) for a, b in paroles if a < coupe])
    if texte:
        c.transcription = f"{c.transcription} {texte}" if c.transcription else texte
    f.audio = _vers_octets(audio[coupe:])
    f.alertes = sorted(alertes) or None
    if fini and suivants:
        f.segment, f.suivant, f.en_tete = suivants[0], 0, None
    return True
