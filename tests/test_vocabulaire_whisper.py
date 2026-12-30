"""Step 13.1f1e3: medical words and drugs from the Israeli registry given to Whisper in EACH language (before: only in
Hebrew), and sentences Whisper makes up removed from the transcript.

Measured on 19/10 on the real sound (13.1f1e2): "Acamol" written "a comal" in English, Norvasc "נורבוסק", Jardiance
"גרדיאנס"; and sentences nobody said: "اشتركوا في القناة" (subscribe to the channel) in the middle of Arabic, "אדוני
היושב-ראש, חבריי חברי הכנסת" (ivrit.ai was trained on Knesset debates).
Fake models: nothing is downloaded or computed (except the token count, if it finds Whisper's vocabulary)."""
import glob
import os
import re
from types import SimpleNamespace

import numpy as np
import pytest

from app import llm
from app.config import get_settings
from app.langues import LANGUES
from app.routers.medicaments import est_medicament_valide

TAUX = 16000
ALPHABETS = {"he": "֐-׿", "ar": "؀-ۿ", "ru": "Ѐ-ӿ", "latin": "A-Za-zÀ-ɏ"}
ALPHABET_DE = {"he": "he", "ar": "ar", "ru": "ru", "en": "latin", "fr": "latin", "es": "latin"}


def segment(texte):
    return SimpleNamespace(text=texte, words=[], avg_logprob=-0.2, no_speech_prob=0.01)


class FauxModele:
    def __init__(self, textes=(" texte",)):
        self.textes, self.appels = textes, []

    def transcribe(self, source, **kw):
        self.appels.append(kw)
        return [segment(t) for t in self.textes], SimpleNamespace(language=kw["language"] or "fr",
                                                                   language_probability=1.0)


@pytest.fixture
def modele(monkeypatch):
    m = FauxModele()
    monkeypatch.setattr(llm.transcription, "_get_whisper", lambda *_: m)
    monkeypatch.setattr(get_settings(), "whisper_initial_prompt", "")
    return m


# ---------- The vocabulary ----------

@pytest.mark.parametrize("langue", LANGUES)
def test_each_language_of_the_app_gets_its_medical_vocabulary(modele, langue):
    llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), langue)
    assert modele.appels[0]["initial_prompt"] == llm.VOCABULAIRE_WHISPER[langue]


def test_unknown_language_gets_no_vocabulary(modele):
    """Language recognised by Whisper itself: a list in another language would push it to translate."""
    llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), None)
    llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "de")
    assert [a["initial_prompt"] for a in modele.appels] == [None, None]


def test_the_setting_still_wins(modele, monkeypatch):
    monkeypatch.setattr(get_settings(), "whisper_initial_prompt", "  Mots du cabinet.  ")
    llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "he")
    assert modele.appels[0]["initial_prompt"] == "Mots du cabinet."


@pytest.mark.parametrize("langue", LANGUES)
def test_vocabulary_is_written_in_the_alphabet_whisper_writes_that_language_in(langue):
    """A list in Latin letters in the middle of Hebrew would push Whisper to change alphabet."""
    texte = llm.VOCABULAIRE_WHISPER[langue]
    for alphabet, lettres in ALPHABETS.items():
        assert bool(re.search(f"[{lettres}]", texte)) == (alphabet == ALPHABET_DE[langue]), alphabet


def test_vocabulary_has_no_number_that_whisper_could_copy():
    """Whisper sometimes copies its prompt when the sound is unclear: a copied number would be a made-up blood pressure or
    dose."""
    assert not any(re.search(r"\d", t) for t in llm.VOCABULAIRE_WHISPER.values())


@pytest.mark.parametrize("langue", ["en", "fr", "es", "he"])
def test_drugs_given_to_whisper_are_in_the_israeli_registry(langue):
    for nom in llm.MEDICAMENTS_WHISPER[langue]:
        assert est_medicament_valide(nom.replace("׳", "'")), nom
        assert nom in llm.VOCABULAIRE_WHISPER[langue]


def test_every_language_names_the_same_drugs():
    """Arabic and Russian: the same brands, written the way they are said (no registry in these alphabets)."""
    nombres = {lg: len(set(noms)) for lg, noms in llm.MEDICAMENTS_WHISPER.items()}
    assert set(llm.MEDICAMENTS_WHISPER) == set(LANGUES) and set(nombres.values()) == {14}, nombres
    assert all(n in llm.VOCABULAIRE_WHISPER[lg] for lg, noms in llm.MEDICAMENTS_WHISPER.items() for n in noms)


def _jetons():
    """Whisper's vocabulary (the same for turbo and ivrit.ai), if it is already downloaded on this computer."""
    tokenizers = pytest.importorskip("tokenizers")
    fichiers = glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--*whisper-large-v3-turbo*/snapshots/*/"
                                            "tokenizer.json"))
    if not fichiers:
        pytest.skip("vocabulaire de Whisper pas téléchargé sur ce poste")
    return tokenizers.Tokenizer.from_file(fichiers[0])


@pytest.mark.parametrize("langue", LANGUES)
def test_vocabulary_fits_in_whisper_prompt(langue):
    """faster-whisper only keeps the LAST 223 tokens of the prompt: beyond that, the start would be lost silently."""
    assert len(_jetons().encode(" " + llm.VOCABULAIRE_WHISPER[langue]).ids) <= llm.JETONS_CONSIGNE_MAX


# ---------- A whole file (dictation to Jarvis) ----------

@pytest.fixture
def fichier(modele, monkeypatch):
    monkeypatch.setattr(get_settings(), "whisper_model_hebreu", "hebreu")
    monkeypatch.setattr(get_settings(), "whisper_language", "")
    monkeypatch.setattr(llm.transcription, "_lire_fichier_audio", lambda path: np.zeros(3 * TAUX, np.float32))

    def langues(probas):
        monkeypatch.setattr(llm.transcription, "langues_probables", lambda audio: probas)
    return langues


def test_a_dictation_in_a_sure_language_gets_that_language_and_its_vocabulary(fichier, modele):
    fichier({"ru": 0.97, "he": 0.02})
    llm.transcription.transcrire("dictee.webm")
    assert modele.appels[0]["language"] == "ru"
    assert modele.appels[0]["initial_prompt"] == llm.VOCABULAIRE_WHISPER["ru"]


def test_an_unsure_dictation_is_left_to_whisper(fichier, modele):
    fichier({"he": 0.4, "ar": 0.35})
    llm.transcription.transcrire("dictee.webm")
    assert modele.appels[0]["language"] is None and modele.appels[0]["initial_prompt"] is None


# ---------- Made-up sentences ----------

def seg(texte, debut, fin):
    return SimpleNamespace(text=texte, start=debut, end=fin, words=[])


class ModeleQuiInvente:
    """What turbo / ivrit.ai returned on 19/10 (capture of the real sound): the last 30 s window of a piece contains
    almost no sound, and Whisper writes a sentence from its training data there."""

    def __init__(self, segments, duree):
        self.segments, self.duree = segments, duree

    def transcribe(self, source, **kw):
        return list(self.segments), SimpleNamespace(language=kw["language"], language_probability=1.0,
                                                    duration=self.duree)


@pytest.mark.parametrize("langue, vrai, invente, duree", [
    ("he", "ובשנה הבאה הפועל לוקחת אליפות, תזכור מה אמרתי.", "אדוני היושב-ראש, חבריי חברי הכנסת,", 30.8),
    ("ar", "نعم", "اشتركوا في القناة", 40.0),
], ids=["knesset", "abonnez-vous"])
def test_a_segment_ending_after_the_sound_is_invented(monkeypatch, langue, vrai, invente, duree):
    """Measured: the made-up sentence "lasts" up to 34.6 s for 30.8 s of sound (39.8 → 69.8 s for 40 s); the real segments
    all end before the end of the sound."""
    m = ModeleQuiInvente([seg(vrai, duree - 3.6, duree - 0.4), seg(invente, duree - 0.2, duree + 3.8)], duree)
    monkeypatch.setattr(llm.transcription, "_get_whisper", lambda *_: m)
    assert llm.transcription.transcrire_audio(np.zeros(int(duree * TAUX), np.float32), langue).texte == vrai


def test_a_real_segment_ending_right_at_the_end_of_the_sound_is_kept(monkeypatch):
    m = ModeleQuiInvente([seg("לא, ממש לא.", 30.0, 32.5)], 32.4)  # seen on 19/10: end at 32.5 s for 32.4 s of sound
    monkeypatch.setattr(llm.transcription, "_get_whisper", lambda *_: m)
    assert llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "he").texte == "לא, ממש לא."


@pytest.mark.parametrize("phrase", ["Thank you for watching!", "Sous-titres réalisés par la communauté d'Amara.org",
                                    "اشتركوا في القناة.", "Субтитры сделал DimaTorzok", "תודה שצפיתם!"])
def test_known_invented_phrases_are_removed_even_inside_the_sound(monkeypatch, phrase):
    """Sentences well known to Whisper (ends of videos and subtitle credits): never said in a consultation. Only a WHOLE
    segment: a real sentence that contains their words is kept."""
    m = ModeleQuiInvente([seg("Bonjour docteur.", 0, 2), seg(phrase, 2, 4), seg("J'ai mal.", 4, 6)], 10.0)
    monkeypatch.setattr(llm.transcription, "_get_whisper", lambda *_: m)
    assert llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "fr").texte == "Bonjour docteur. J'ai mal."


def test_a_real_sentence_containing_those_words_is_kept(monkeypatch):
    m = ModeleQuiInvente([seg("Thank you for watching over my mother, doctor.", 0, 3)], 10.0)
    monkeypatch.setattr(llm.transcription, "_get_whisper", lambda *_: m)
    assert llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "en").texte == ("Thank you for watching over my mother, "
                                                                           "doctor.")


def test_removed_words_are_not_put_back_by_their_timestamps(monkeypatch):
    """Mixed languages (13.1f1e1): the timestamped words of a removed segment do not come back into the text."""
    vrai = SimpleNamespace(text=" نعم", start=37.8, end=39.8, words=[SimpleNamespace(start=37.8, end=39.8, word=" نعم")])
    faux = SimpleNamespace(text=" اشتركوا في القناة", start=39.8, end=69.8,
                           words=[SimpleNamespace(start=39.8, end=69.8, word=" اشتركوا")])
    monkeypatch.setattr(llm.transcription, "_get_whisper", lambda *_: ModeleQuiInvente([vrai, faux], 40.0))
    t = llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "ar", mots=True)
    assert t.texte == "نعم" and t.mots == ((37.8, 39.8, " نعم"),)
