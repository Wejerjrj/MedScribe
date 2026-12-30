"""The real audio of the live listening eval (step 13.1f1c): a consultation from the scenarios read by the Windows synthetic
voices, recorded as in the browser (WebM/Opus 32 kbit/s, one chunk every 30 s), to go through the server's real chain
(`app/flux.py`, real Whisper) in `evals/ecoute_eval.py`.

OneCore voices installed on the owner's PC (19/10): Hebrew (Asaf only), Russian, English, Arabic; NO French voice: a scenario
in French can only be played with a recording (`--audio`, the owner's fake appointment). A line that mixes two languages
("הבנתי. Мама, пить...") is read by two voices. The sounds are kept in `evals/son/` (name = fingerprint of the text: a
changed text is read again).

Synthetic voices are cleaner than a real practice (no noise, no accent, no two people speaking at once): `bruit_db` adds
background noise; the real test remains the owner's recording, then real doctors.
"""

import hashlib
import json
import subprocess
import tempfile
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple
from xml.sax.saxutils import escape

import av
import numpy as np

from evals.ecoute_scenarios import A, M, P

SONS = Path(__file__).parent / "son"
TAUX = 48000  # Opus du navigateur
DEBIT = 32000  # 32 kbit/s, comme l'enregistreur (13.1b2)
TRAME = 960  # 20 ms
TRAME_AAC = 1024  # trame de l'AAC (MP4 de Safari)

ALPHABETS = {"he": (0x0590, 0x05FF), "ru": (0x0400, 0x04FF), "ar": (0x0600, 0x06FF)}

# (voice, SSML language, pitch) per language and per person. A single Hebrew voice: the patient speaks higher, the companion
# lower, so that it is not a single voice from start to finish.
VOIX = {
    "he": {M: ("Microsoft Asaf", "he-IL", "+0%"), P: ("Microsoft Asaf", "he-IL", "+35%"),
           A: ("Microsoft Asaf", "he-IL", "-20%")},
    "ru": {M: ("Microsoft Pavel", "ru-RU", "+0%"), P: ("Microsoft Irina", "ru-RU", "+0%"),
           A: ("Microsoft Irina", "ru-RU", "+25%")},
    "en": {M: ("Microsoft David", "en-US", "+0%"), P: ("Microsoft Zira", "en-US", "+0%"),
           A: ("Microsoft Hazel", "en-GB", "+0%")},
    "ar": {M: ("Microsoft Naayf", "ar-SA", "+0%"), P: ("Microsoft Hoda", "ar-EG", "+0%"),
           A: ("Microsoft Hoda", "ar-EG", "+25%")},
}

# WinRT from Windows PowerShell 5.1: a list of requests (SSML → WAV file) read from a JSON in UTF-8.
SCRIPT_PS = r"""param([string]$demandes)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and
    $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Attendre($op, [Type]$type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime] | Out-Null
$s = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
if (-not $demandes) { [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | ForEach-Object { $_.DisplayName }; exit 0 }
foreach ($d in (Get-Content -Raw -Encoding UTF8 $demandes | ConvertFrom-Json)) {
    $son = Attendre ($s.SynthesizeSsmlToStreamAsync($d.ssml)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $lecture = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($son.GetInputStreamAt(0))
    $sortie = [System.IO.File]::Create($d.fichier)
    $lecture.CopyTo($sortie)
    $sortie.Close()
    $lecture.Close()
}
"""


# ---------- Les voix ----------

def _alphabet(mot: str) -> str | None:
    for langue, (debut, fin) in ALPHABETS.items():
        if any(debut <= ord(c) <= fin for c in mot):
            return langue
    return None


def passages(texte: str, langues_parlees: list[str]) -> list[tuple[str, str]]:
    """A line split into single-language passages, each for its voice. Words without their own alphabet (digits, "TSH")
    are read by the passage's voice; a line all in Latin letters is in English or French."""
    morceaux: list[list] = []  # [langue ou None, mots]
    for mot in texte.split():
        langue = _alphabet(mot)
        if morceaux and (langue is None or morceaux[-1][0] in (None, langue)):
            morceaux[-1][0] = morceaux[-1][0] or langue
            morceaux[-1][1].append(mot)
        else:
            morceaux.append([langue, [mot]])
    latine = "en" if "en" in langues_parlees else "fr"
    return [(langue or latine, " ".join(mots)) for langue, mots in morceaux]


def manque(scenario: dict) -> str | None:
    """Why this scenario cannot be read by the synthetic voices (None: it can be)."""
    langues = {lg for r in scenario["repliques"] for lg, _ in passages(r[1], scenario["langues_parlees"])}
    sans = sorted(langues - set(VOIX))
    return f"pas de voix de synthèse pour : {', '.join(sans)} (rejouer un enregistrement : --audio)" if sans else None


def ssml(texte: str, langue: str, locuteur: str) -> str:
    nom, code, hauteur = VOIX[langue][locuteur]
    return (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{code}">'
            f'<voice name="{nom}"><prosody pitch="{hauteur}">{escape(texte)}</prosody></voice></speak>')


def _powershell(*arguments: str) -> str:
    with tempfile.TemporaryDirectory() as dossier:
        script = Path(dossier) / "voix.ps1"
        script.write_text(SCRIPT_PS, encoding="utf-8-sig")  # BOM : PowerShell 5.1 lit alors le script en UTF-8
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                            str(script), *arguments], capture_output=True, text=True, check=False)  # code read right after
    if r.returncode:
        raise RuntimeError(f"synthèse vocale de Windows en échec : {r.stderr.strip()[:500]}")
    return r.stdout


@cache
def voix_installees() -> frozenset[str]:
    return frozenset(ligne.strip() for ligne in _powershell().splitlines() if ligne.strip())


def synthetiser(demandes: list[tuple[str, Path]]) -> None:
    """Each SSML read into its WAV file, in a single PowerShell call (its start costs ~1 s)."""
    with tempfile.TemporaryDirectory() as dossier:
        liste = Path(dossier) / "demandes.json"
        liste.write_text(json.dumps([{"ssml": x, "fichier": str(f)} for x, f in demandes], ensure_ascii=False),
                         encoding="utf-8")
        _powershell(str(liste))
    absents = [f.name for _, f in demandes if not f.exists()]
    if absents:
        raise RuntimeError(f"synthèse vocale : fichiers non écrits {absents[:3]}")


# ---------- Le son ----------

def lire(fichier: Path) -> np.ndarray:
    """Any audio file (WAV, M4A from the Windows recorder, WebM...) → mono 48 kHz, float32."""
    convertir = av.AudioResampler(format="s16", layout="mono", rate=TAUX)
    morceaux = []
    with av.open(str(fichier)) as f:
        for trame in f.decode(f.streams.audio[0]):
            morceaux += [t.to_ndarray().reshape(-1) for t in convertir.resample(trame)]
    morceaux += [t.to_ndarray().reshape(-1) for t in convertir.resample(None)]
    return np.concatenate(morceaux).astype(np.float32) / 32768 if morceaux else np.zeros(0, np.float32)


class Enregistrement(NamedTuple):
    segments: list[np.ndarray]  # one per recorder (a cut stops the first, "Resume" starts another)
    fins: list[float]  # end of each line, in seconds of RECORDED audio (the cut time does not exist)


def assembler(scenario: dict, sons: list[np.ndarray], pause_s: float, bruit_db: float | None = None) -> Enregistrement:
    """The lines one after the other: a pause after each, then the silence written in the scenario (examination); after
    the line of the `coupure`, this silence is not recorded: a new recorder takes over."""
    segments, courant, fins, n = [], [], [], 0
    pause = np.zeros(int(pause_s * TAUX), np.float32)
    for r, s in zip(scenario["repliques"], sons, strict=True):
        courant.append(s)
        n += len(s)
        fins.append(n / TAUX)
        courant.append(pause)
        n += len(pause)
        silence = r[2] if len(r) > 2 else 0
        if silence and scenario.get("coupure") and r[1].endswith(scenario["coupure"]):
            segments.append(np.concatenate(courant))
            courant = []
        elif silence:
            courant.append(np.zeros(int(silence * TAUX), np.float32))
            n += len(courant[-1])
    if courant:
        segments.append(np.concatenate(courant))
    if bruit_db is not None:  # background noise, the same at every trial
        hasard = np.random.default_rng(0)
        segments = [s + hasard.normal(0, 10 ** (bruit_db / 20), len(s)).astype(np.float32) for s in segments]
    return Enregistrement(segments, fins)


def enregistrement(scenario: dict, pause_s: float, bruit_db: float | None = None,
                   repertoire: Path = SONS) -> Enregistrement:
    """The scenario read by the synthetic voices (sounds already read taken from the folder)."""
    repertoire.mkdir(parents=True, exist_ok=True)
    demandes, par_replique = [], []
    for r in scenario["repliques"]:
        fichiers = []
        for langue, texte in passages(r[1], scenario["langues_parlees"]):
            x = ssml(texte, langue, r[0])
            f = repertoire / f"{hashlib.sha1(x.encode()).hexdigest()[:16]}.wav"
            fichiers.append(f)
            if not f.exists() and all(f != g for _, g in demandes):
                demandes.append((x, f))
        par_replique.append(fichiers)
    if demandes:
        synthetiser(demandes)
    return assembler(scenario, [np.concatenate([lire(f) for f in fs]) for fs in par_replique], pause_s, bruit_db)


# ---------- Comme le navigateur ----------

class _Sortie:
    """Output that cannot be rewound: the muxer writes each Cluster once finished, like a live recording (bytes already
    "sent" no longer change)."""

    def __init__(self):
        self.octets = bytearray()

    def write(self, b) -> int:
        self.octets += b
        return len(b)


def webm(pcm: np.ndarray) -> tuple[bytes, list[tuple[float, int]]]:
    """Audio → WebM/Opus 32 kbit/s, and after each 20 ms frame: (seconds encoded, bytes already written)."""
    sortie, ecritures = _Sortie(), []
    s16 = np.clip(np.round(pcm * 32767), -32768, 32767).astype(np.int16)
    s16 = np.pad(s16, (0, -len(s16) % TRAME))
    with av.open(sortie, "w", format="webm") as conteneur:
        piste = conteneur.add_stream("libopus", rate=TAUX, layout="mono")
        piste.bit_rate = DEBIT
        for i in range(0, len(s16), TRAME):
            trame = av.AudioFrame.from_ndarray(s16[i:i + TRAME].reshape(1, -1), format="s16", layout="mono")
            trame.rate, trame.pts = TAUX, i
            for p in piste.encode(trame):
                conteneur.mux(p)
            ecritures.append(((i + TRAME) / TAUX, len(sortie.octets)))
        for p in piste.encode(None):
            conteneur.mux(p)
    return bytes(sortie.octets), ecritures


def mp4(pcm: np.ndarray) -> tuple[bytes, list[tuple[float, int]]]:
    """Audio → fragmented MP4/AAC, one fragment per second: what iPhone Safari sends (18.7b). Same returns as `webm`."""
    sortie, ecritures = _Sortie(), []
    s16 = np.clip(np.round(pcm * 32767), -32768, 32767).astype(np.int16)
    s16 = np.pad(s16, (0, -len(s16) % TRAME_AAC))
    options = {"movflags": "frag_keyframe+empty_moov+default_base_moof", "frag_duration": "1000000"}
    with av.open(sortie, "w", format="mp4", options=options) as conteneur:
        piste = conteneur.add_stream("aac", rate=TAUX, layout="mono")
        piste.bit_rate = DEBIT
        for i in range(0, len(s16), TRAME_AAC):
            trame = av.AudioFrame.from_ndarray(s16[i:i + TRAME_AAC].reshape(1, -1), format="s16", layout="mono")
            trame.rate, trame.pts = TAUX, i
            for p in piste.encode(trame):
                conteneur.mux(p)
            ecritures.append(((i + TRAME_AAC) / TAUX, len(sortie.octets)))
        for p in piste.encode(None):
            conteneur.mux(p)
    return bytes(sortie.octets), ecritures


def paquets(octets: bytes, ecritures: list[tuple[float, int]], morceau_s: float) -> list[bytes]:
    """One chunk every `morceau_s` seconds, cut in the MIDDLE of the Cluster being written: the browser sends what it has,
    the server must wait for the complete Cluster (the hard case of 13.1b)."""
    coupes, k = [], 1
    for j, (t, n) in enumerate(ecritures):
        if t >= k * morceau_s:
            suivant = next((m for _, m in ecritures[j:] if m > n), len(octets))
            coupes.append((n + suivant) // 2)
            k += 1
    bornes = sorted({0, *(c for c in coupes if 0 < c < len(octets)), len(octets)})
    return [octets[a:b] for a, b in pairwise(bornes)]
