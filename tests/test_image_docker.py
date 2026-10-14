"""Étape 5.2 : image Docker plus légère, sans le paquet système ffmpeg.

faster-whisper décode l'audio avec PyAV, qui embarque ses propres bibliothèques FFmpeg : le programme ffmpeg du
système n'est jamais appelé. Les formats envoyés par les navigateurs (WebM et OGG/Opus pour Chrome et Firefox,
MP4/AAC pour Safari) doivent donc se décoder sans lui.
"""

import math
import shutil
from pathlib import Path

import av
import numpy as np
import pytest
from faster_whisper.audio import decode_audio

RACINE = Path(__file__).resolve().parent.parent


def test_dockerfile_installs_no_system_package():
    lignes = (RACINE / "Dockerfile").read_text(encoding="utf-8").splitlines()
    instructions = "\n".join(ligne for ligne in lignes if not ligne.lstrip().startswith("#")).lower()
    assert "ffmpeg" not in instructions and "apt-get" not in instructions


def _une_seconde_de_son(chemin: Path, codec: str) -> None:
    with av.open(str(chemin), "w") as sortie:
        flux = sortie.add_stream(codec, rate=48000)
        t = np.arange(48000) / 48000
        trame = av.AudioFrame.from_ndarray((0.3 * np.sin(2 * math.pi * 440 * t)).astype(np.float32).reshape(1, -1),
                                           format="flt", layout="mono")
        trame.sample_rate = 48000
        for paquet in [*flux.encode(trame), *flux.encode(None)]:
            sortie.mux(paquet)


@pytest.mark.parametrize("extension, codec", [(".webm", "libopus"), (".ogg", "libopus"), (".mp4", "aac")])
def test_browser_audio_decodes_without_system_ffmpeg(tmp_path, monkeypatch, extension, codec):
    chemin = tmp_path / f"dictee{extension}"
    _une_seconde_de_son(chemin, codec)
    monkeypatch.setenv("PATH", "")  # aucun programme ffmpeg joignable
    assert shutil.which("ffmpeg") is None
    audio = decode_audio(str(chemin))  # ce que fait faster-whisper avant de transcrire
    assert 0.95 < len(audio) / 16000 < 1.1  # une seconde, rééchantillonnée à 16 kHz
