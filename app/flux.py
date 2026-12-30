"""Live listening to the consultation (step 13.1b): the audio arrives in chunks DURING the consultation, it is transcribed as
it goes and erased as soon as it is.

The browser makes ONE continuous recording (WebM/Opus; MP4/AAC on iPhone, 18.7b) and sends a chunk of it every ~30 s. Only
the first chunk of a recording carries the header: the server keeps it and puts it back in front of each new piece.
A piece decodes without loss only from the start of a "Cluster" (trial of 18/10: cut elsewhere, up to a whole Cluster of
audio lost): we decode only complete Clusters, the last one waits for the next chunk, however the browser splits its uploads.
Then we transcribe only up to the LAST SILENCE: never a word cut in two, nor duplicated text; the rest (already decoded)
waits for the next round.

Nothing is lost if recording stops: each received chunk stays in the database (encrypted) until its transcript is saved, in
the same transaction. One round at a time per consultation (`verrou`).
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

TAUX = 16000  # samples per second of the decoded audio (Whisper's)
EBML = b"\x1a\x45\xdf\xa3"  # start of every WebM file
CLUSTER = b"\x1f\x43\xb6\x75"
TIMECODE = 0xE7  # first element of a Cluster
SILENCE_FIN = int(0.6 * TAUX)  # audio that ends with at least this much silence: everything is transcribed
RESTE_MAX = 90 * TAUX  # continuous speech without the slightest silence: we cut anyway
# Language of each passage (13.1f1e1), settings chosen on 1,096 REAL passages of the server (real sound of the 8 scenarios,
# the hour in Hebrew included): 1,094 right. A single certain detection is not enough: `base` is sometimes 99% sure that a 2
# to 3 s Hebrew passage is Arabic (with ONE passage: Arabic added, 56 passages out of 715 wrong).
SEUIL_SURE = 0.9  # below this (among the possible languages): the passage takes the language of the one before
SEUIL_ENTENDUE = 0.9  # unexpected language but recognised just as surely…
DUREE_ENTENDUE = 3 * TAUX  # …on a passage of at least 3 s (no false certain detection measured beyond that)…
FOIS_ENTENDUE = 2  # …and twice: possible for the rest of the consultation
JOINT = int(0.3 * TAUX)  # silence between passages of the same language transcribed together
PAQUET_MAX = 400  # chunk numbers of one recording (400 × 30 s ≈ 3 h 20)
SEGMENT_MAX = 50  # recorders of one consultation (resumed after a cut, 13.1c)
DUREE_PAQUET_MAX_MS = 10 * 60 * 1000  # announced duration of a chunk (~30 s usually): beyond this, an absurd value

# Step 14.3c: audio of a listening session cut and never resumed, erased after this delay without a chunk or a resume (once
# everything is transcribed); an interrupted consultation is usually resumed the same day.
ABANDON_JOURS = 7
MANQUANT = "serveur.direct_passage_manquant"
ILLISIBLE = "serveur.direct_passage_illisible"


# ---------- WebM ----------

def debuts_de_cluster(octets: bytes) -> list[int]:
    """Positions of the Clusters: the id, a valid EBML size (known, or "unknown" like Chrome live), then the Timecode. The
    4 bytes of the id alone can appear by chance in compressed audio."""
    positions, i = [], octets.find(CLUSTER)
    while i != -1:
        taille = i + len(CLUSTER)
        if taille < len(octets) and octets[taille]:
            longueur = 9 - octets[taille].bit_length()  # EBML number: as many bytes as leading zeros + 1
            if taille + longueur < len(octets) and octets[taille + longueur] == TIMECODE:
                positions.append(i)
        i = octets.find(CLUSTER, i + 1)
    return positions


def en_tete(premier_paquet: bytes) -> bytes | None:
    """Header (WebM: everything before the first Cluster; MP4: `ftyp` + `moov`, before the first fragment); None if this
    is not the start of a recording."""
    if premier_paquet.startswith(EBML):
        debuts = debuts_de_cluster(premier_paquet)
        return premier_paquet[:debuts[0]] if debuts else None
    if est_mp4(premier_paquet):
        debuts = debuts_de_fragment(premier_paquet)
        tete = premier_paquet[:debuts[0]] if debuts else b""
        return tete if MOOV in {type_ for _, type_ in _boites(tete)} else None
    return None


# ---------- Fragmented MP4 (iPhone Safari, step 18.7b) ----------
# Safari before 18.4 does not record in WebM but in MP4/AAC: with an upload every second, `ftyp` + `moov` (the header) then
# one fragment per second (`moof` + `mdat`). Same principle as the Clusters: the header is put back in front of complete
# fragments. Boxes are read one after the other (size then type): a "moof" that appears by chance in the audio is never taken
# for a fragment, unlike the Clusters, which must be searched for.

FTYP, MOOV, MOOF = b"ftyp", b"moov", b"moof"


def est_mp4(octets: bytes) -> bool:
    return octets[4:8] == FTYP


def _boites(octets: bytes):
    """(position, type) of the top-level boxes, from the start; stops at a box whose first 8 bytes are missing or whose
    size is impossible (the last one, cut by the upload, is still given)."""
    i = 0
    while i + 8 <= len(octets):
        taille, type_ = int.from_bytes(octets[i:i + 4], "big"), octets[i + 4:i + 8]
        if taille == 1:  # taille sur 8 octets
            if i + 16 > len(octets):
                yield i, type_  # its size has not arrived yet
                return
            taille = int.from_bytes(octets[i + 8:i + 16], "big")
        if 0 < taille < 8:
            return  # impossible: not a box
        yield i, type_
        if not taille:  # 0 = "until the end of the file": nothing after
            return
        i += taille


def debuts_de_fragment(octets: bytes) -> list[int]:
    """Positions of the fragments (`moof` boxes); `octets` starts at the start of a box."""
    return [i for i, type_ in _boites(octets) if type_ == MOOF]


def debuts_de_morceaux(tete: bytes | None, octets: bytes) -> list[int]:
    """Where the audio after this header can be cut without loss: fragments in MP4, Clusters in WebM."""
    return debuts_de_fragment(octets) if tete and est_mp4(tete) else debuts_de_cluster(octets)


def _decoder(octets: bytes) -> np.ndarray:
    """WebM or MP4 → 16 kHz mono audio (float32), through the same library as Whisper (PyAV)."""
    from faster_whisper.audio import decode_audio

    return decode_audio(io.BytesIO(octets), sampling_rate=TAUX)


def _decoder_sans_perte(tete: bytes, octets: bytes, alertes: set[str]) -> np.ndarray:
    """A damaged passage loses only its own Clusters, never the rest of the chunk."""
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
    """Speech passages (Silero VAD shipped with faster-whisper), in samples."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    options = VadOptions(min_silence_duration_ms=500, speech_pad_ms=200)
    return [(p["start"], p["end"]) for p in get_speech_timestamps(audio, options)]


def point_de_coupe(paroles: list[tuple[int, int]], n: int, fin: bool) -> int:
    """How far to transcribe `n` samples without cutting a word: everything if the audio ends with a silence (or if it is
    the end), otherwise up to the middle of the last silence; 0 = wait for what follows."""
    if fin or not paroles or n - paroles[-1][1] >= SILENCE_FIN:
        return n
    if len(paroles) >= 2:
        return (paroles[-2][1] + paroles[-1][0]) // 2
    return n if n >= RESTE_MAX else 0


# ---------- Langues ----------

def langues_attendues(medecin, patient) -> list[str]:
    """Languages in which the consultation can take place: that of the patient's messages, the doctor's, Hebrew (Israel).
    Another language is accepted only if it is heard with certainty (`choisir_langues`)."""
    return list(dict.fromkeys(x for x in (patient.langue_messages, medecin.langue, "he") if x))


def choisir_langues(probas: list[dict[str, float]], durees: list[int], attendues: list[str], etat: dict) -> list[str]:
    """Language of each passage, chosen among the possible languages (never Arabic for a badly recognised Hebrew passage,
    13.1f1c). `etat` (kept on `flux_audio`, updated): languages heard with certainty, certain passages of those that
    are not yet, language of the last passage, from one chunk to the next."""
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
            langue = derniere  # "כן", "Да": too short to be sure, it is the same person going on
        choix.append(langue)
        derniere = langue
    etat.update(entendues=entendues, sures=sures, derniere=derniere)
    return choix


def transcrire_passage(audio: np.ndarray, paroles: list[tuple[int, int]], attendues: list[str], etat: dict) -> str:
    """The language of each passage first (small model), then ONE Whisper call per language, with the language forced: the
    whole piece if there is only one (the usual case), otherwise the passages of each language put end to end, and each
    word put back in the place of its passage (Whisper's timings). No speech: Whisper is not called."""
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
        morceaux, places, debut = [], [], 0  # places: (start, end) of each passage in the audio put end to end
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


# ---------- Receiving ----------

def recevoir(db: Session, f: FluxAudio, segment: int, numero: int, contenu: bytes, duree_ms: int = 0) -> bool:
    """Stores a chunk (encrypted). False if we already have it (sent again by the browser): it is ignored, its duration
    too."""
    if segment < f.segment or (segment == f.segment and numero < f.suivant):
        return False  # already transcribed (and erased)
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
    """"Finish": the browser says how many chunks it sent for its last recorder. A chunk lost at the very end would not
    show otherwise (nothing comes after it to reveal the gap)."""
    if segment < f.segment:
        return
    deja = f.suivant if segment == f.segment else 0  # these are transcribed (and erased)
    recus = {n for (n,) in db.query(PaquetAudio.numero).filter_by(flux_id=f.id, segment=segment)}
    if any(n not in recus for n in range(deja, envoyes)):
        f.alertes = sorted(set(f.alertes or []) | {MANQUANT})


# ---------- Transcription ----------

_verrous: dict[int, threading.Lock] = {}
_verrous_garde = threading.Lock()

# Step 14.3g: the local lock is only valid for ONE process; a second worker (or the API) could transcribe the same chunk at
# the same time. A shared Redis lock is added to it. Bounded lifetime: a process killed in the middle of a round does not
# block the consultation forever (the longest round, Whisper on an hour, stays below it).
DUREE_VERROU_S = 20 * 60
ATTENTE_VERROU_S = 0.5
_LIBERER = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end"


def cle_verrou(cid: int) -> str:
    return f"verrou_flux:{cid}"


def _prendre_redis(cid: int, jeton: str, attendre: bool) -> bool | None:
    """True if the shared lock is ours, False if it is taken elsewhere. Redis unreachable: None, we go on (the local lock
    stays), like the rate limiter."""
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
    # Only if it is still ours (expired then taken by another one: we do not touch it). Redis missing: it will expire.
    with suppress(redis.RedisError):
        redis_client.eval(_LIBERER, 1, cle_verrou(cid), jeton)


@contextmanager
def verrou(cid: int, attendre: bool):
    """Only one round at a time per consultation, across all processes. A chunk that arrives during a round does not wait
    (the next chunk or the end will pick it up); the end, however, waits: it must transcribe everything."""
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
            jeton = ""  # nothing to give back on Redis
    try:
        yield pris
    finally:
        if pris:
            if jeton:
                _rendre_redis(cid, jeton)
            v.release()


def avancer(db: Session, c: Consultation) -> bool:
    """Transcribes everything that can be, one commit per round: a Whisper failure undoes only the current round, its
    chunks stay for the next one. True when the recording is finished AND everything is transcribed."""
    f = c.flux
    if get_settings().llm_backend == "stub":  # demo without Whisper: nothing to decode, a fixed text at the end
        # The chunks that follow each other count as transcribed (`segment` / `suivant`, like `_tour`, resume included):
        # otherwise `signaler_manquants` thinks they are lost and the demo shows "a part is missing" on a complete recording
        # (20.3).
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
    """Step 14.3c: live listening sessions without a chunk or a resume since ABANDON_JOURS. Like "Finish" for the audio:
    everything left is transcribed (nothing heard is lost), then the audio is erased; the consultation offers "Start the
    writing again" from the text. Whisper failing: nothing is erased, a new try next time.
    Returns the number of consultations whose audio was erased."""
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
            except Exception:  # Whisper unavailable: the audio stays, we will try again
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
    """One round: the chunks that follow each other → complete Clusters decoded → transcribed up to the last silence. When
    the recorder is finished ("Finish", or a new one has started), everything left is transcribed, gaps included.
    False if there was nothing to do."""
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
        prendre = du_segment  # a chunk will never arrive: we transcribe what is left and report it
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
        alertes.add(MANQUANT)  # the start of this recording (its header) never arrived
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
