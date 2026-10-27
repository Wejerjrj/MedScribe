"""Étape 13.1f3c : corriger gratuitement ce que Whisper entend mal (vrai son sur Opus, 13.1f3).
(a) Le dossier du patient (allergies, antécédents, traitements de fond) est donné à l'IA APRÈS la transcription, pour
reconnaître un nom déformé (« וסק » entendu, « נורווסק » / Norvasc au dossier) ; jamais une source de faits du jour.
(b) Tension en hébreu « 100 על 60 » souvent transcrite « מעל 60 » : jamais un chiffre deviné, la valeur est signalée."""

import json

from app import llm, notes
from tests.conftest import CONSENTEMENT, TEXTE, text_reply
from tests.test_medicaments_israel import SORTIE

DOSSIER = "Allergies : non renseignées. Antécédents : hypertension. Traitements de fond : Norvasc 10 mg, Concor 5 mg."


# ---------- Compte-rendu ----------

def test_report_request_gives_the_patient_file_after_the_transcription(claude):
    claude.replies += [text_reply(json.dumps(SORTIE, ensure_ascii=False))] * 2
    llm.compte_rendu.extract_from_text("וסק 10 מג נוסף לפני שבועיים.", None, "he", DOSSIER)
    llm.compte_rendu.extract_from_text("וסק 10 מג נוסף לפני שבועיים.", None, "he")
    avec, sans = (r["body"]["messages"][0]["content"] for r in claude.requests)
    assert avec.startswith("Transcription:\n") and avec.index("PATIENT FILE") > avec.index("וסק")
    assert "Norvasc 10 mg" in avec.split("PATIENT FILE")[1]
    assert "PATIENT FILE" not in sans


def test_report_rules_say_how_to_use_the_file_and_the_misheard_blood_pressure():
    regles = llm.build_system_prompt(None, "he")
    fichier = regles.split("PATIENT FILE")[1][:600].lower()
    assert "never" in fichier and "recognize" in fichier  # reconnaître un nom, jamais copier un fait
    assert "מעל 60" in regles and "100 על 60" in regles
    assert llm.PROMPT_VERSION == "v3.17"


def test_every_report_path_passes_the_patient_file(client, auth, patient, monkeypatch):
    """Texte collé, fichier audio, écoute en direct : les trois chemins donnent le dossier."""
    client.put(f"/api/patients/{patient['id']}", json={"nom": "Dupont", "prenom": "Jean",
                                                         "traitements_fond": "Norvasc 10 mg"}, headers=auth)
    recus = []

    def faux(texte_ou_chemin, prefs=None, langue="fr", dossier=None):
        from tests.conftest import fake_extraction
        recus.append(dossier)
        return fake_extraction()

    monkeypatch.setattr(llm.compte_rendu, "extract_from_text", faux)
    monkeypatch.setattr(llm.compte_rendu, "extract_from_audio", faux)
    client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    client.post(f"/api/patients/{patient['id']}/consultations/audio", data={"consentement": CONSENTEMENT},
                files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)
    assert len(recus) == 2 and all("Norvasc 10 mg" in (d or "") for d in recus)


# ---------- Notes en direct ----------

def test_notes_get_the_patient_file_after_the_cache():
    contenu = notes.requete(["וסק 10 מג"], [], "he", DOSSIER)["messages"][0]["content"]
    assert "cache_control" in contenu[-2] and "PATIENT FILE" in contenu[-1]["text"]
    assert "Norvasc 10 mg" in contenu[-1]["text"]
    assert "PATIENT FILE" not in notes.requete(["x"], [], "he")["messages"][0]["content"][-1]["text"]


def test_notes_rules_say_how_to_use_the_file_and_the_misheard_blood_pressure():
    regles = notes.NOTES_REGLES
    assert "PATIENT FILE" in regles and "מעל 60" in regles and "{" not in regles  # règles fixes (cache commun)
