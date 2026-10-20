"""Étape 12.10 : base officielle des médicaments du ministère de la Santé israélien, pour un cabinet en Israël.

Une base par pays du cabinet : la liste française (BDPM) en France, le registre israélien en Israël. Elle sert aux
alertes du brouillon (médicament inventé ou hors base), aux outils de Jarvis et à l'autocomplétion.
"""

import json
from datetime import date

import pytest

from app import llm
from app.data import maj_israel
from app.i18n import t
from app.routers.medicaments import est_medicament_valide
from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance
from tests.conftest import CONSENTEMENT, text_reply, texte_systeme
from tests.test_jarvis import chat, jarvis_appelle
from tests.test_pays import PROFIL_IL, connecter, inscrire

# ---------- Mise à jour depuis le registre officiel ----------

def fiche(nom: str, nom_he: str, substances=("PARACETAMOL",), veterinaire=False, annule=False,
          date_annulation="1900-01-01T00:00:00") -> dict:
    """Une fiche au format du service `GetMedicines` du registre (champs utiles seulement)."""
    return {"tradeName": nom, "tradeNameHeb": nom_he, "veterinaryUse": "כן" if veterinaire else "לא",
            "canceled": "כן" if annule else "לא", "cancelDate": date_annulation,
            "components": [{"componentDesc": s, "dosage": "500 MG"} for s in substances]}


def reponse(*fiches: dict, statut: int = 200) -> bytes:
    return json.dumps({"returnObject": {"medicinesList": list(fiches), "totalRows": len(fiches)},
                       "statusCode": statut, "message": "Success"}, ensure_ascii=False).encode("utf-8")


@pytest.fixture
def peu_exigeant(monkeypatch):
    monkeypatch.setattr(maj_israel, "MINIMUM_NOMS", 1)


def test_keeps_human_drugs_in_english_hebrew_and_their_active_substances(peu_exigeant):
    noms = maj_israel.extraire_noms(reponse(
        fiche("ACAMOL ® TEVA TABLETS", "אקמול ® טבע טבליות"),
        fiche("ACAMOL ® TEVA TABLETS ", " אקמול ® טבע טבליות"),  # doublon (espaces en trop) : une seule entrée
        fiche("MOXYPEN NEW CAPSULES", "מוקסיפן חדש כמוסות", substances=("AMOXICILLIN",)),
        fiche("AAGENT VETERINARY", "אאגנט וטרינרי", substances=("GENTAMICIN",), veterinaire=True),
    ), aujourdhui=date(2026, 10, 18))
    assert noms == sorted(["ACAMOL ® TEVA TABLETS", "AMOXICILLIN", "MOXYPEN NEW CAPSULES", "PARACETAMOL",
                           "אקמול ® טבע טבליות", "מוקסיפן חדש כמוסות"])
    assert "GENTAMICIN" not in noms  # substance d'un médicament vétérinaire seulement


def test_cancelled_registration_is_dropped_once_its_date_has_passed(peu_exigeant):
    noms = maj_israel.extraire_noms(reponse(
        fiche("ANCIEN", "ישן", substances=(), annule=True, date_annulation="2026-08-30T00:00:00"),
        fiche("BIENTOT RETIRE", "בקרוב", substances=(), annule=True, date_annulation="2026-12-01T00:00:00"),
    ), aujourdhui=date(2026, 10, 18))
    assert noms == ["BIENTOT RETIRE", "בקרוב"]  # encore vendu jusqu'à sa date d'annulation


def test_html_error_page_is_refused():
    with pytest.raises(maj_israel.FichierInvalide, match="HTML"):
        maj_israel.extraire_noms(b"<!DOCTYPE HTML><html><body>403 ERROR</body></html>")


@pytest.mark.parametrize("contenu, motif", [
    (b"pas du json", "JSON"),
    (json.dumps({"returnObject": None, "statusCode": 500, "message": "Error"}).encode(), "500"),
    (json.dumps({"statusCode": 200, "returnObject": {"autre": []}}).encode(), "medicinesList"),
])
def test_unexpected_answer_is_refused(contenu, motif, peu_exigeant):
    with pytest.raises(maj_israel.FichierInvalide, match=motif):
        maj_israel.extraire_noms(contenu)


def test_truncated_list_is_refused():
    with pytest.raises(maj_israel.FichierInvalide, match="attendus"):
        maj_israel.extraire_noms(reponse(fiche("ACAMOL", "אקמול")))


def test_refused_download_leaves_the_list_untouched(tmp_path, capsys):
    avant = maj_israel.CIBLE.read_bytes()
    faux = tmp_path / "medicaments.json"
    faux.write_bytes(b"<html>erreur</html>")
    assert maj_israel.main(["--fichier", str(faux)]) == 1
    assert maj_israel.CIBLE.read_bytes() == avant and "refusé" in capsys.readouterr().err


def test_written_list_has_a_traceability_header(tmp_path):
    cible = tmp_path / "medicaments_il.txt"
    maj_israel.ecrire(["ACAMOL", "אקמול"], cible)
    lignes = cible.read_text(encoding="utf-8").splitlines()
    assert lignes[0].startswith("# Source : ") and "registries.health.gov.il" in lignes[0]
    assert "2 noms" in lignes[1] and lignes[-2:] == ["ACAMOL", "אקמול"]


def test_the_shipped_israeli_list_is_the_official_one():
    lignes = maj_israel.CIBLE.read_text(encoding="utf-8").splitlines()
    assert "registries.health.gov.il" in lignes[0]
    noms = [n for n in lignes if n and not n.startswith("#")]
    assert len(noms) >= maj_israel.MINIMUM_NOMS and noms == sorted(set(noms))


# ---------- Une base par pays ----------

@pytest.mark.parametrize("nom", [
    # Marques israéliennes (lettres latines ou hébraïques), molécules en anglais, avec ou sans dosage
    "Acamol", "acamol 500 mg", "ACAMOL TEVA", "אקמול", "אקמול 500 מ\"ג", "Optalgin", "אופטלגין",
    "Moxypen", "Moxypen Forte 250 mg", "מוקסיפן", "Augmentin 875 mg", "Nurofen", "Eltroxin 50 mcg", "Glucomin",
    "Ventolin", "Concor 5 mg", "Dexamol", "Mounjaro", "מאונג'רו", "מאונג׳רו",  # geresh ASCII ou hébreu
    "Paracetamol", "Amoxicillin 500 mg", "Ibuprofen", "Metformin 850 mg", "Salbutamol", "Levothyroxine",
    "Dipyrone", "Vitamin D3", "Vitamin D",
])
def test_israeli_drugs_are_recognised_in_an_israeli_practice(nom):
    assert est_medicament_valide(nom, "IL")


@pytest.mark.parametrize("nom", [
    "Doliprane", "Spasfon",  # marques françaises : pas vendues en Israël, à signaler
    "Acamolix", "Moxypenol 500 mg", "אקמוליקס",  # inventés
    "Sodium", "Vitamin", "Children", "Tablets", "Cream", "Syrup", "טבליות", "סירופ",  # trop vagues
    "", "500 mg",
])
def test_unknown_or_vague_names_are_flagged_in_an_israeli_practice(nom):
    assert not est_medicament_valide(nom, "IL")


def test_french_practice_keeps_the_french_list():
    assert est_medicament_valide("Doliprane") and est_medicament_valide("Doliprane", "FR")
    assert not est_medicament_valide("Acamol", "FR") and not est_medicament_valide("Optalgin", "FR")


def test_unknown_country_falls_back_to_the_french_list():
    assert est_medicament_valide("Doliprane", None) and est_medicament_valide("Doliprane", "XX")


# ---------- Autocomplétion selon le pays du cabinet ----------

@pytest.fixture
def auth_il(client):
    assert inscrire(client, **PROFIL_IL, langue="fr", numero_licence="12345").status_code == 201
    return connecter(client)


def chercher(client, headers, q):
    r = client.get("/api/medicaments/search", params={"q": q}, headers=headers)
    assert r.status_code == 200
    return r.json()["resultats"]


def test_search_uses_the_israeli_registry_in_an_israeli_practice(client, auth_il):
    assert chercher(client, auth_il, "acamol") and all("ACAMOL" in n for n in chercher(client, auth_il, "acamol"))
    assert any("אקמול" in n for n in chercher(client, auth_il, "אקמ"))
    assert chercher(client, auth_il, "doli") == []


def test_search_keeps_the_french_list_in_a_french_practice(client, auth_fr):
    assert chercher(client, auth_fr, "acamol") == []
    assert any("DOLIPRANE" in n for n in chercher(client, auth_fr, "doli"))


# ---------- Alertes du brouillon ----------

TRANSCRIPTION = "יש לה חום וכאבי ראש. אני רושם לה אקמול 500 מ\"ג שלוש פעמים ביום."


def extraction(nom: str) -> Extraction:
    return Extraction(
        transcription=TRANSCRIPTION,
        compte_rendu=CompteRendu(motif_consultation="Fièvre et céphalées.", symptomes=["fièvre"],
                                 diagnostic_presume="Non spécifié"),
        ordonnance=Ordonnance(medicaments=[Medicament(nom=nom, posologie="500 mg 3 fois par jour")],
                              examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(champ="motif", citation="יש לה חום וכאבי ראש"),
                  Extrait(champ=f"medicament:{nom}", citation="אקמול 500 מ\"ג שלוש פעמים ביום")])


def test_draft_checks_drugs_against_the_practice_country():
    assert llm.check_grounding(extraction("Acamol 500 mg"), "IL") == []
    assert llm.check_grounding(extraction("Doliprane 500 mg"), "IL") == [
        t("serveur.alerte_medicament_hors_base", nom="Doliprane 500 mg")]
    assert llm.check_grounding(extraction("Acamol 500 mg"), "FR") == [
        t("serveur.alerte_medicament_hors_base", nom="Acamol 500 mg")]


def test_extraction_prompt_asks_for_israeli_registry_names_in_an_israeli_practice():
    israel = llm.build_system_prompt(None, "he", "IL")
    assert "Israeli Ministry of Health" in israel and "Latin letters" in israel and "Acamol" in israel
    france = llm.build_system_prompt(None, "fr", "FR")
    assert "Israeli Ministry of Health" not in france
    assert llm.build_system_prompt(None, "fr") == france  # France par défaut (évals, anciens appels)
    assert llm.PROMPT_VERSION == "v3.17"


SORTIE = {
    "compte_rendu": {"motif_consultation": "Fièvre et céphalées.", "symptomes": ["fièvre"],
                     "diagnostic_presume": "Non spécifié"},
    "ordonnance": {"medicaments": [{"nom": "Acamol 500 mg", "posologie": "3 fois par jour"}],
                   "examens_a_realiser": [], "recommandations_generales": ""},
    "extraits": [{"champ": "motif", "citation": "יש לה חום וכאבי ראש"},
                 {"champ": "medicament:Acamol 500 mg", "citation": "אקמול 500 מ\"ג שלוש פעמים ביום"}],
    "langue_transcription": "he",
}


def test_israeli_consultation_end_to_end(client, auth_il, claude):
    patient = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=auth_il).json()
    claude.replies.append(text_reply(json.dumps(SORTIE, ensure_ascii=False)))
    r = client.post(f"/api/patients/{patient['id']}/consultations/text",
                    json={"transcription": TRANSCRIPTION, "consentement": CONSENTEMENT}, headers=auth_il)
    assert r.status_code == 201 and r.json()["warnings"] == []
    assert "Israeli Ministry of Health" in claude.requests[0]["body"]["system"]


def test_audio_worker_passes_the_practice_country(client, auth_il, monkeypatch):
    recu = []

    def extraction_audio(path, prefs=None, langue="fr", pays="FR", dossier=None):
        recu.append(pays)
        return extraction("Acamol 500 mg")

    monkeypatch.setattr(llm, "extract_from_audio", extraction_audio)
    patient = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=auth_il).json()
    r = client.post(f"/api/patients/{patient['id']}/consultations/audio", data={"consentement": CONSENTEMENT},
                    files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth_il)
    c = client.get(f"/api/consultations/{r.json()['id']}", headers=auth_il).json()
    assert recu == ["IL"] and c["status"] == "draft" and c["warnings"] == []


# ---------- Jarvis ----------

@pytest.fixture
def brouillon_il(client, auth_il, fake_llm):
    patient = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=auth_il).json()
    r = client.post(f"/api/patients/{patient['id']}/consultations/text",
                    json={"transcription": TRANSCRIPTION, "consentement": CONSENTEMENT}, headers=auth_il)
    return patient, r.json()["id"]


def test_jarvis_adds_an_israeli_drug_and_refuses_a_french_brand(client, auth_il, brouillon_il, claude):
    patient, cid = brouillon_il
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Moxypen 500 mg", posologie="3 x/j")
    chat(client, auth_il)
    noms = [m["nom"] for m in client.get(f"/api/consultations/{cid}", headers=auth_il).json()["ordonnance"]["medicaments"]]
    assert "Moxypen 500 mg" in noms

    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Doliprane", posologie="1 g")
    chat(client, auth_il)
    resultat = claude.requests[-1]["body"]["messages"][-1]["content"][0]
    assert resultat["is_error"] and "base officielle" in resultat["content"]


def test_jarvis_is_told_how_drugs_are_named_in_an_israeli_practice(client, auth_il, claude):
    claude.replies.append(text_reply("Bonjour."))
    chat(client, auth_il, "Bonjour")

    assert "Acamol" in texte_systeme(claude.requests[0]) and "ministère de la Santé israélien" in texte_systeme(
        claude.requests[0])


def test_jarvis_rules_stay_the_same_for_every_practice():
    """Cache de prompt : la consigne israélienne vit dans le bloc du médecin, jamais dans les règles communes."""
    assert "Acamol" not in llm.JARVIS_REGLES and "israélien" not in llm.JARVIS_REGLES
