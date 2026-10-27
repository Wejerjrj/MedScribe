"""Langue reconnue PASSAGE par passage dans l'écoute en direct (étape 13.1f1e1).

Avant : une langue par paquet de 30 s ; quand l'hébreu dominait, la phrase russe du patient était écrite en lettres
hébraïques (13.1f1d). Maintenant un petit modèle (`WHISPER_MODEL_LANGUE`) reconnaît la langue de chaque passage parmi
les langues attendues, un passage peu sûr prend celle de son voisin, et chaque langue est transcrite en un appel.
"""
from types import SimpleNamespace

import numpy as np
import pytest

from app import flux, llm

TAUX = flux.TAUX


def p(**probas):
    return probas


# ---------- La règle ----------

def test_language_is_chosen_among_expected_ones_only():
    etat = {}
    # L'arabe sort premier mais n'est pas attendu (hébreu en lettres arabes, 13.1f1c) : l'hébreu est retenu.
    assert flux.choisir_langues([p(ar=0.6, he=0.35, en=0.05)], [3 * TAUX], ["he"], etat) == ["he"]


def test_a_language_heard_surely_twice_becomes_possible_for_the_rest_of_the_consultation():
    etat = {}
    langues = flux.choisir_langues([p(he=0.98), p(ru=0.95, he=0.04), p(ru=0.97, he=0.02), p(he=0.5, ru=0.45)],
                                   [3 * TAUX] * 4, ["he"], etat)
    assert langues == ["he", "he", "ru", "ru"]  # le 1er passage russe ne suffit pas ; le dernier, peu sûr, suit
    assert etat == {"entendues": ["ru"], "sures": {"ru": 2}, "derniere": "ru"}
    # Paquet suivant : le russe reste possible, la dernière langue aussi.
    assert flux.choisir_langues([p(ru=0.7, he=0.3)], [TAUX], ["he"], etat) == ["ru"]


def test_one_wrong_but_sure_passage_never_adds_a_language():
    """Vu le 19/10 sur l'heure en hébreu (vrais passages du serveur) : `base` est sûr à 99 % qu'un passage d'hébreu de
    2,7 s est de l'arabe ; l'arabe ajouté sur UN passage → 56 passages d'hébreu écrits en lettres arabes ensuite."""
    etat = {}
    langues = flux.choisir_langues([p(ar=0.993, he=0.005), p(he=0.6, ar=0.4)], [int(3.2 * TAUX), 2 * TAUX], ["he"],
                                   etat)
    assert langues == ["he", "he"] and etat["entendues"] == []


def test_a_short_or_unsure_detection_never_counts():
    etat = {}
    flux.choisir_langues([p(ru=0.99)] * 3, [int(2.7 * TAUX)] * 3, ["he"], etat)  # moins de 3 s : jamais assez sûr
    flux.choisir_langues([p(ar=0.85, he=0.1)] * 3, [5 * TAUX] * 3, ["he"], etat)  # pas assez sûr
    assert etat["entendues"] == [] and etat["sures"] == {}


def test_an_unsure_passage_takes_the_language_of_the_previous_one():
    etat = {"derniere": "fr"}
    # « Oui » : trop court pour Whisper, qui hésite ; le passage d'avant (paquet précédent) était en français.
    assert flux.choisir_langues([p(he=0.55, fr=0.45)], [TAUX // 2], ["fr", "he"], etat) == ["fr"]
    # Sûr : il garde sa langue, même si elle change.
    assert flux.choisir_langues([p(he=0.97, fr=0.02)], [TAUX], ["fr", "he"], etat) == ["he"]


def test_first_unsure_passage_takes_the_most_probable_expected_language():
    assert flux.choisir_langues([p(en=0.4, he=0.35, fr=0.25)], [TAUX], ["fr", "he"], {}) == ["he"]


def test_expected_languages_come_from_the_patient_the_doctor_and_hebrew():
    medecin = SimpleNamespace(langue="fr")
    assert flux.langues_attendues(medecin, SimpleNamespace(langue_messages="ru")) == ["ru", "fr", "he"]
    assert flux.langues_attendues(medecin, SimpleNamespace(langue_messages=None)) == ["fr", "he"]
    assert flux.langues_attendues(SimpleNamespace(langue="he"), SimpleNamespace(langue_messages="")) == ["he"]


# ---------- La transcription ----------

class FauxWhisper:
    """Chaque passage est un plateau d'amplitude v : sa langue est donnée par `langues[v]`, ses mots sont « vN-k »."""

    def __init__(self, langues):
        self.langues, self.appels, self.detections = langues, [], 0

    def probables(self, audio):
        self.detections += 1
        v = round(float(np.max(np.abs(audio))) * 10)
        return {self.langues[v]: 0.99}

    def transcrire(self, audio, langue=None, mots=False):
        self.appels.append((langue, mots, len(audio)))
        trouves, i = [], 0
        while i < len(audio):
            if audio[i] == 0:
                i += 1
                continue
            j = i
            while j < len(audio) and audio[j] == audio[i]:
                j += 1
            v = round(float(audio[i]) * 10)
            trouves += [(i / TAUX, (i + j) / 2 / TAUX, f" v{v}-1"), ((i + j) / 2 / TAUX, j / TAUX, f" v{v}-2")]
            i = j
        texte = "".join(m for _, _, m in trouves).strip()
        return llm.Transcription(texte, langue, 1.0, tuple(trouves) if mots else ())


def audio_de(plateaux):
    """1 s par valeur : 0 = silence, sinon un passage de parole d'amplitude valeur / 10."""
    return np.concatenate([np.full(TAUX, v / 10, np.float32) for v in plateaux])


def paroles_de(plateaux):
    return [(i * TAUX, (i + 1) * TAUX) for i, v in enumerate(plateaux) if v]


@pytest.fixture
def faux(monkeypatch):
    def installer(langues):
        w = FauxWhisper(langues)
        monkeypatch.setattr(llm.transcription, "langues_probables", w.probables)
        monkeypatch.setattr(llm.transcription, "transcrire_audio", w.transcrire)
        return w
    return installer


def test_one_language_packet_is_transcribed_in_one_call_with_that_language(faux):
    w = faux({1: "he", 2: "he"})
    plateaux = [1, 0, 2, 0]
    texte = flux.transcrire_passage(audio_de(plateaux), paroles_de(plateaux), ["he"], {})
    assert texte == "v1-1 v1-2 v2-1 v2-2"
    assert w.appels == [("he", False, 4 * TAUX)]  # le morceau entier, comme avant, langue imposée
    assert w.detections == 2


def test_mixed_packet_one_call_per_language_and_words_back_in_order(faux):
    w = faux({1: "he", 2: "ru", 3: "he", 4: "ru"})
    plateaux = [1, 0, 2, 0, 3, 0, 4]
    etat = {"entendues": ["ru"], "sures": {"ru": 2}}
    texte = flux.transcrire_passage(audio_de(plateaux), paroles_de(plateaux), ["he"], etat)
    assert texte == "v1-1 v1-2 v2-1 v2-2 v3-1 v3-2 v4-1 v4-2"  # l'ordre de la consultation
    assert [(lg, mots) for lg, mots, _ in w.appels] == [("he", True), ("ru", True)]  # un appel par langue
    # Chaque appel ne reçoit que ses passages (plus un court silence entre eux), pas tout le paquet.
    assert all(n < 3 * TAUX for _, _, n in w.appels)
    assert etat["derniere"] == "ru"


def test_no_speech_calls_nothing(faux):
    w = faux({})
    assert flux.transcrire_passage(np.zeros(TAUX, np.float32), [], ["he"], {}) == ""
    assert w.appels == [] and w.detections == 0


# ---------- Le modèle de la langue ----------

class Extracteur:
    nb_max_frames = 3000  # 30 s

    def __call__(self, audio):
        return np.zeros((80, len(audio) // 160))  # une trame toutes les 10 ms


class FauxModeleLangue:
    def __init__(self):
        self.feature_extractor = Extracteur()
        self.encodes = []
        self.model = SimpleNamespace(detect_language=lambda enc: [[("<|ru|>", 0.7), ("<|he|>", 0.2)]])

    def encode(self, features):
        self.encodes.append(features.shape)
        return "sortie"


def test_language_model_reads_the_first_30_seconds_padded(monkeypatch):
    m = FauxModeleLangue()
    monkeypatch.setattr(llm.transcription, "_get_whisper_langue", lambda: m)
    assert llm.transcription.langues_probables(np.zeros(2 * TAUX, np.float32)) == {"ru": 0.7, "he": 0.2}
    assert llm.transcription.langues_probables(np.zeros(45 * TAUX, np.float32)) == {"ru": 0.7, "he": 0.2}
    assert m.encodes == [(80, 3000), (80, 3000)]  # toujours une fenêtre de 30 s, ni plus ni moins


def test_forced_language_and_word_timestamps_are_passed_to_whisper(monkeypatch):
    appels = []

    class Modele:
        def transcribe(self, audio, **kw):
            appels.append(kw)
            mot = SimpleNamespace(start=0.0, end=0.4, word=" Да")
            return [SimpleNamespace(text=" Да", words=[mot])], SimpleNamespace(language="ru", language_probability=1)

    monkeypatch.setattr(llm.transcription, "_get_whisper", lambda *_: Modele())
    t = llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "ru", mots=True)
    assert t.texte == "Да" and t.langue == "ru" and t.mots == ((0.0, 0.4, " Да"),)
    assert appels[0]["language"] == "ru" and appels[0]["word_timestamps"] is True
    t = llm.transcription.transcrire_audio(np.zeros(TAUX, np.float32), "he")
    assert appels[1]["initial_prompt"] == llm.VOCABULAIRE_WHISPER["he"] and appels[1]["word_timestamps"] is False
    assert t.mots == ()
