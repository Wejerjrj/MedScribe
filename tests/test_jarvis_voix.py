"""Étape 10.6 : parler à Jarvis. Le navigateur enregistre une courte dictée, le serveur la transcrit avec Whisper EN
LOCAL (comme les consultations) et renvoie le texte ; l'audio reste en mémoire (14.3f2), rien n'est conservé.
"""

import pytest

from app import llm
from tests.conftest import make_doctor
from tests.test_llm import FakeWhisper, whisper  # noqa: F401  (fixture)

URL = "/api/copilot/transcrire"


def dicter(client, auth, contenu=b"fake-audio", nom="dictee.webm", type_="audio/webm"):
    return client.post(URL, files={"audio": (nom, contenu, type_)}, headers=auth)


def test_dictation_is_transcribed(client, auth, whisper):  # noqa: F811
    modele = whisper(FakeWhisper([" Ouvre le dossier ", "de Jean Dupont. "]))
    r = dicter(client, auth)
    assert r.status_code == 200 and r.json() == {"texte": "Ouvre le dossier de Jean Dupont."}
    assert modele.appels and modele.appels[0]["vad_filter"] is True  # mêmes réglages que les consultations


def test_the_dictation_is_transcribed_from_memory(client, auth, monkeypatch):
    """Jamais écrite sur le disque (étape 14.3f2, voir aussi test_audio_chiffre.py)."""
    recu = []
    monkeypatch.setattr(llm.transcription, "transcrire", lambda source: recu.append(source.read()) or "Ouvre l'agenda.")
    assert dicter(client, auth).status_code == 200 and recu == [b"fake-audio"]


def test_a_failed_transcription_gives_its_error(client, auth, monkeypatch):
    def echec(source):
        raise llm.LLMError("Impossible d'extraire la voix de ce fichier audio (format illisible ?).", status=422)

    monkeypatch.setattr(llm.transcription, "transcrire", echec)
    r = dicter(client, auth)
    assert r.status_code == 422 and "illisible" in r.json()["detail"]


def test_silence_is_reported(client, auth, whisper):  # noqa: F811
    whisper(FakeWhisper([]))
    r = dicter(client, auth)
    assert r.status_code == 422 and "rien entendu" in r.json()["detail"]


@pytest.mark.parametrize("nom,contenu,code", [("virus.exe", b"x", 415), ("dictee.webm", b"", 400),
                                              ("dictee.webm", b"0" * (5 * 1024 * 1024 + 1), 413)],
                         ids=["format", "vide", "trop_lourd"])
def test_bad_files_are_refused(client, auth, monkeypatch, nom, contenu, code):
    monkeypatch.setattr(llm.transcription, "transcrire", lambda path: pytest.fail("rien ne doit être transcrit"))
    assert dicter(client, auth, contenu, nom).status_code == code


def test_dictation_requires_login(client):
    assert client.post(URL, files={"audio": ("d.webm", b"x", "audio/webm")}).status_code == 401


def test_whisper_unavailable(client, auth, monkeypatch):
    def indisponible(*_):
        raise RuntimeError("modèle absent")

    monkeypatch.setattr(llm.transcription, "_get_whisper", indisponible)
    assert dicter(client, auth).status_code == 503


def test_consultation_audio_still_uses_the_same_transcription(whisper, monkeypatch):  # noqa: F811
    """Refactorisation : extract_from_audio passe par transcrire() (même Whisper, mêmes réglages)."""
    whisper(FakeWhisper([" Bonjour docteur, je tousse depuis trois jours. "]))
    recu = []
    monkeypatch.setattr(llm.compte_rendu, "extract_from_text", lambda texte, *a: recu.append(texte) or "ok")
    assert llm.compte_rendu.extract_from_audio("a.webm") == "ok" and recu == ["Bonjour docteur, je tousse depuis trois jours."]


def test_each_doctor_can_dictate(client, monkeypatch):
    monkeypatch.setattr(llm.transcription, "transcrire", lambda path: "Bonjour Jarvis.")
    assert dicter(client, make_doctor(client, "autre@example.com")).json() == {"texte": "Bonjour Jarvis."}
