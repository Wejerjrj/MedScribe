"""Étape 11.9 : consultation dans n'importe quelle langue. Le compte-rendu est rédigé dans la langue du MÉDECIN ; la
langue parlée est conservée et affichée ; les citations restent dans la langue d'origine et prouvent ce qui a été dit
(y compris un médicament nommé dans une autre langue) ; les alertes du brouillon sont dans la langue du médecin."""

import json
from pathlib import Path

import pytest

from app import llm
from app.i18n import t
from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance
from tests.conftest import AUDIO, CONSENTEMENT, text_reply

STATIC = Path(__file__).parent.parent / "app" / "static"
TRANSCRIPTION_HE = "המטופלת משתעלת שלושה ימים עם חום. אני רושם לה אמוקסיצילין 1 גרם בבוקר ובערב."
SORTIE = {
    "compte_rendu": {"motif_consultation": "Toux depuis trois jours avec fièvre.", "symptomes": ["toux", "fièvre"],
                     "diagnostic_presume": "Non spécifié"},
    "ordonnance": {"medicaments": [{"nom": "Amoxicillin", "posologie": "1 g matin et soir"}],
                   "examens_a_realiser": [], "recommandations_generales": ""},
    "extraits": [{"champ": "motif", "citation": "משתעלת שלושה ימים עם חום"},
                 {"champ": "medicament:Amoxicillin", "citation": "אמוקסיצילין 1 גרם בבוקר ובערב"}],
    "langue_transcription": "he",
}


def extraction(medicaments=("Amoxicillin",), extraits=None, diagnostic="Non spécifié") -> Extraction:
    return Extraction(
        transcription=TRANSCRIPTION_HE,
        compte_rendu=CompteRendu(motif_consultation="Toux.", symptomes=["toux"], diagnostic_presume=diagnostic),
        ordonnance=Ordonnance(medicaments=[Medicament(nom=m, posologie="1 g") for m in medicaments],
                              examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(**e) for e in (SORTIE["extraits"] if extraits is None else extraits)])


# ---------- Consignes ----------

@pytest.mark.parametrize("code, nom", [("fr", "FRENCH"), ("he", "HEBREW"), ("ar", "ARABIC"), ("ru", "RUSSIAN"),
                                       ("en", "ENGLISH"), ("es", "SPANISH")])
def test_report_is_written_in_the_doctor_language(code, nom):
    consignes = llm.build_system_prompt(None, code)
    assert f"Write every free-text field in {nom}" in consignes
    assert f'write "{t("pdf.non_specifie", code)}"' in consignes  # « Non spécifié » dans sa langue
    assert "langue_transcription" in consignes and "any language" in consignes


def test_global_output_language_setting_is_gone():
    from app.config import Settings

    assert "output_language" not in Settings.model_fields  # remplacé par la langue de chaque médecin


def test_spoken_language_is_required_from_the_ai_but_tolerated_if_missing():
    assert "langue_transcription" in llm.EXTRACTION_SCHEMA["required"]
    sans = {k: v for k, v in SORTIE.items() if k != "langue_transcription"}
    assert llm._parse(json.dumps(sans), TRANSCRIPTION_HE).langue_source is None  # jamais de compte-rendu perdu
    assert llm._parse(json.dumps(SORTIE), TRANSCRIPTION_HE).langue_source == "he"
    invalide = {**SORTIE, "langue_transcription": "Hebrew"}
    assert llm._parse(json.dumps(invalide), TRANSCRIPTION_HE).langue_source is None


# ---------- Contrôles du brouillon ----------

def test_medicine_named_in_another_language_is_proved_by_its_quotation():
    """« Amoxicillin » dans un compte-rendu en français, « אמוקסיצילין » dans la transcription : la citation, copiée
    mot pour mot, prouve qu'il a été prescrit. Avant 11.9 : « ALERTE IA : invention probable »."""
    assert llm.check_grounding(extraction(), "IL") == []


def test_medicine_without_quotation_is_still_flagged():
    alertes = llm.check_grounding(extraction(extraits=[SORTIE["extraits"][0]]), "IL")
    assert alertes == [t("serveur.alerte_medicament_non_entendu", nom="Amoxicillin")]


def test_quotation_must_really_be_in_the_transcription():
    faux = [SORTIE["extraits"][0], {"champ": "medicament:Amoxicillin", "citation": "פניצילין"}]
    alertes = llm.check_grounding(extraction(extraits=faux), "IL")
    assert t("serveur.alerte_medicament_non_entendu", nom="Amoxicillin") in alertes


@pytest.mark.parametrize("code", ["he", "ar", "ru", "es", "en"])
def test_unspecified_diagnosis_is_recognised_in_every_language(code):
    """Sans cela, un compte-rendu en hébreu sans diagnostic déclenchait « Diagnostic présumé sans citation »."""
    assert llm.check_grounding(extraction(diagnostic=t("pdf.non_specifie", code)), "IL") == []


# ---------- Parcours complet ----------

@pytest.fixture
def russophone(client, auth):
    assert client.put("/api/auth/reglages", json={"langue": "ru"}, headers=auth).status_code == 200


@pytest.mark.usefixtures("russophone")
def test_text_consultation_uses_the_doctor_language_and_keeps_the_spoken_one(client, auth, patient, claude):
    claude.replies.append(text_reply(json.dumps(SORTIE)))
    r = client.post(f"/api/patients/{patient['id']}/consultations/text",
                    json={"transcription": TRANSCRIPTION_HE, "consentement": CONSENTEMENT}, headers=auth)
    assert r.status_code == 201 and r.json()["langue_source"] == "he"
    consignes = claude.requests[0]["body"]["system"]
    assert "Write every free-text field in RUSSIAN" in (consignes if isinstance(consignes, str) else json.dumps(consignes))
    assert client.get(f"/api/consultations/{r.json()['id']}", headers=auth).json()["langue_source"] == "he"


@pytest.mark.usefixtures("russophone")
def test_draft_warnings_are_written_in_the_doctor_language(client, auth, patient, claude):
    sans_citation = {**SORTIE, "extraits": [SORTIE["extraits"][0]]}
    claude.replies.append(text_reply(json.dumps(sans_citation)))
    r = client.post(f"/api/patients/{patient['id']}/consultations/text",
                    json={"transcription": TRANSCRIPTION_HE, "consentement": CONSENTEMENT}, headers=auth)
    assert r.json()["warnings"] == [t("serveur.alerte_medicament_non_entendu", "ru", nom="Amoxicillin")]


def test_drug_safety_alert_is_written_in_the_doctor_language(claude, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_backend", "anthropic")
    claude.replies.append(text_reply("Аллергия на пенициллин: амоксициллин противопоказан."))
    alerte = llm.audit_pharmacologique({"medicaments": [{"nom": "Amoxicillin"}]}, "Allergies : pénicilline.", "ru")
    assert alerte == t("serveur.alerte_pharmaco", "ru", texte="Аллергия на пенициллин: амоксициллин противопоказан.")
    assert "en russe (Русский)" in claude.last["body"]["messages"][0]["content"]


@pytest.mark.usefixtures("russophone")
def test_audio_worker_works_in_the_doctor_language(client, auth, patient, monkeypatch):
    """Tâche de fond (audio) : la langue du médecin arrive jusqu'à l'IA, et une erreur s'affiche dans sa langue."""
    recu = []

    def panne(path, prefs=None, langue="fr", pays="FR", dossier=None):
        recu.append(langue)
        raise RuntimeError("panne")

    monkeypatch.setattr(llm, "extract_from_audio", panne)
    r = client.post(f"/api/patients/{patient['id']}/consultations/audio", data=AUDIO,
                    files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)
    c = client.get(f"/api/consultations/{r.json()['id']}", headers=auth).json()
    assert recu == ["ru"]
    assert c["status"] == "error" and c["warnings"] == [t("serveur.analyse_erreur_inattendue", "ru")]


def test_interface_shows_the_spoken_language():
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    debut = source.index("async function viewConsultation(")
    corps = source[debut:source.index("\n}\n", debut)]
    assert 'tr("consult.langue_parlee", { langue: nomLangue(c.langue_source) })' in corps
    assert 'new Intl.DisplayNames([langue], { type: "language" })' in source
