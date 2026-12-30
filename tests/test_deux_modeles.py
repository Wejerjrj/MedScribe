"""Step 13.1f1e2: two Whisper models — `large-v3-turbo` (general) and ivrit.ai (Hebrew passages) —, loaded once, 8 cores,
limited retries; the dictation to Jarvis also chooses its model.
Fake models: nothing is downloaded or computed."""
from types import SimpleNamespace

import numpy as np
import pytest

from app import llm
from app.config import get_settings

TAUX = 16000


class FauxModele:
    def __init__(self, nom):
        self.nom, self.appels = nom, []

    def transcribe(self, source, **kw):
        self.appels.append(kw)
        langue = kw["language"] or "fr"
        return [SimpleNamespace(text=f" texte {self.nom}", words=[])], SimpleNamespace(language=langue,
                                                                                         language_probability=1.0)


@pytest.fixture
def deux_modeles(monkeypatch):
    """Production settings: a general model + a model for Hebrew; the "loaded" models are kept."""
    s = get_settings()
    monkeypatch.setattr(s, "whisper_model", "general")
    monkeypatch.setattr(s, "whisper_model_hebreu", "hebreu")
    monkeypatch.setattr(s, "whisper_language", "")
    charges = {}
    monkeypatch.setattr(llm.transcription, "_charger_whisper", lambda nom: charges.setdefault(nom, FauxModele(nom)))
    return charges


def test_hebrew_passages_go_to_the_hebrew_model_the_others_to_the_general_one(deux_modeles):
    audio = np.zeros(TAUX, np.float32)
    assert llm.transcription.transcrire_audio(audio, "he").texte == "texte hebreu"
    assert llm.transcription.transcrire_audio(audio, "ru").texte == "texte general"
    assert llm.transcription.transcrire_audio(audio, None).texte == "texte general"
    assert deux_modeles["hebreu"].appels[0]["initial_prompt"] == llm.VOCABULAIRE_WHISPER["he"]
    assert [a["initial_prompt"] for a in deux_modeles["general"].appels] == [llm.VOCABULAIRE_WHISPER["ru"], None]


def test_without_a_hebrew_model_hebrew_stays_on_the_general_one(deux_modeles, monkeypatch):
    monkeypatch.setattr(get_settings(), "whisper_model_hebreu", "")
    assert llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "he").texte == "texte general"
    assert list(deux_modeles) == ["general"]


def test_each_model_is_loaded_once_with_the_chosen_cpu_threads(monkeypatch):
    import faster_whisper
    s = get_settings()
    for cle, valeur in (("whisper_model", "general"), ("whisper_model_hebreu", "hebreu"),
                        ("whisper_model_langue", "langue"), ("whisper_cpu_threads", 8)):
        monkeypatch.setattr(s, cle, valeur)
    construits = []

    class Modele:
        def __init__(self, nom, **kw):
            construits.append((nom, kw["cpu_threads"]))

    monkeypatch.setattr(faster_whisper, "WhisperModel", Modele)
    monkeypatch.setattr(llm.transcription, "_modeles_whisper", {})
    for _ in range(3):
        llm.transcription._get_whisper("he"), llm.transcription._get_whisper("ar"), llm.transcription._get_whisper(), llm.transcription._get_whisper_langue()
    assert construits == [("hebreu", 8), ("general", 8), ("langue", 8)]  # 3 models in memory, each once


def test_retries_are_bounded(deux_modeles):
    """faster-whisper redoes a failed window up to 6 times (temperatures 0 to 1): a chunk could cost 6 times its time
    (rounds of 48 to 68 s in 13.1f1c). At most one retry."""
    llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "he")
    temperatures = deux_modeles["hebreu"].appels[0]["temperature"]
    assert temperatures == llm.WHISPER_TEMPERATURES and len(temperatures) == 2 and temperatures[0] == 0


# ---------- A whole file (dictation to Jarvis, consultation sent in one block) ----------

@pytest.fixture
def fichier(deux_modeles, monkeypatch):
    lu = []
    monkeypatch.setattr(llm.transcription, "_lire_fichier_audio", lambda path: lu.append(path) or np.zeros(3 * TAUX, np.float32))

    def langues(probas):
        monkeypatch.setattr(llm.transcription, "langues_probables", lambda audio: probas)
        return lu
    return langues


def test_a_hebrew_dictation_goes_to_the_hebrew_model(fichier, deux_modeles):
    lu = fichier({"he": 0.8, "ar": 0.1})
    assert llm.transcription.transcrire("dictee.webm") == "texte hebreu" and lu == ["dictee.webm"]
    assert deux_modeles["hebreu"].appels[0]["language"] == "he"


@pytest.mark.parametrize("probas, langue", [({"ru": 0.99, "he": 0.01}, "ru"), ({"he": 0.4, "ar": 0.35}, None)],
                         ids=["russe", "peu_sur"])
def test_other_or_unsure_dictations_go_to_the_general_model(fichier, deux_modeles, probas, langue):
    """Certain language: imposed (and its medical words, 13.1f1e3); uncertain: the general model recognises it itself."""
    fichier(probas)
    assert llm.transcription.transcrire("dictee.webm") == "texte general"
    assert deux_modeles["general"].appels[0]["language"] == langue and "hebreu" not in deux_modeles


def test_language_model_failure_falls_back_to_the_general_model(fichier, deux_modeles, monkeypatch):
    fichier({})

    def echec(audio):
        raise llm.LLMError("absent", status=503)

    monkeypatch.setattr(llm.transcription, "langues_probables", echec)
    assert llm.transcription.transcrire("dictee.webm") == "texte general"


def test_unreadable_file_gives_a_clear_error(deux_modeles, monkeypatch):
    def illisible(path):
        raise RuntimeError("Invalid data found when processing input")

    monkeypatch.setattr(llm.transcription, "_lire_fichier_audio", illisible)
    with pytest.raises(llm.LLMError) as e:
        llm.transcription.transcrire("corrompu.webm")
    assert e.value.status == 422 and "illisible" in str(e.value)


def test_language_forced_in_the_settings_skips_detection(fichier, deux_modeles, monkeypatch):
    lu = fichier({"fr": 1.0})
    monkeypatch.setattr(get_settings(), "whisper_language", "he")
    assert llm.transcription.transcrire("dictee.webm") == "texte hebreu" and lu == []
