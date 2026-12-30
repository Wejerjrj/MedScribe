"""Step 11.10b: Jarvis uses the received documents VALIDATED by the doctor (history, summary before consultation, search
across the practice's patients), and a PDF can be uploaded from its chat.

A document still "to review" is never shown to Jarvis (the AI may have got it wrong). The content of a document comes from
outside: it is presented to Jarvis as data, never as an instruction. Values and reference ranges as written. Upload from
the chat with no record open: the server looks for the names of the doctor's patients in the text of the PDF (without AI,
nothing is saved) and Jarvis suggests the record; the doctor chooses."""


import pytest

from app import fichiers, llm
from app.database import SessionLocal
from app.models import AuditLog, Patient
from tests.conftest import TEXTE, make_doctor
from tests.interface import source_js
from tests.test_documents_recus import pdf, pdf_scanne
from tests.test_jarvis import appel_outil, chat, tour_outils, tour_texte
from tests.test_jarvis_patients import resultat_outil

BILAN = {"type_document": "biologie", "titre": "Bilan sanguin", "date_document": "2026-10-08",
         "emetteur": "Laboratoire central", "patient_nom": "DUPONT Jean", "conclusion": "",
         "resume": "Numération et glycémie.", "langue_document": "fr",
         "resultats": [{"nom": "Hémoglobine", "valeur": "13,2", "unite": "g/dL", "normes": "13,4 - 16,7", "ligne": ""},
                       {"nom": "Glycémie à jeun", "valeur": "1,32", "unite": "g/L", "normes": "0,70 - 1,05",
                        "ligne": ""}]}
RADIO = {"type_document": "imagerie", "titre": "Radiographie thoracique", "date_document": "2026-10-02",
         "emetteur": "Centre d'imagerie du Parc", "patient_nom": "DUPONT Jean", "resultats": [],
         "conclusion": "Discrète opacité réticulaire basale droite, à contrôler à distance.",
         "resume": "Radio du thorax de face et de profil.", "langue_document": "fr"}


def document(patient_id: int, analyse: dict, statut: str = "valide", nom: str = "document.pdf") -> int:
    """A received document, filed as the review would have left it (without going through the AI)."""
    with SessionLocal() as db:
        p = db.get(Patient, patient_id)
        f = fichiers.enregistrer(db, p.doctor_id, p, pdf(), nom, "document")
        f.analyse, f.alertes, f.statut = analyse, [], statut
        db.commit()
        return f.id


def outil_et_resultat(client, auth, claude, outil: str, **arguments) -> str:
    claude.replies += [tour_outils(appel_outil(outil, **arguments)), tour_texte("ok")]
    chat(client, auth, "Question")
    return resultat_outil(claude)["content"]


def journal(action: str) -> list[AuditLog]:
    with SessionLocal() as db:
        return db.query(AuditLog).filter(AuditLog.action == action).all()


# ---------- Historique ----------

def test_history_gives_validated_documents_as_written(client, auth, patient, claude):
    bilan = document(patient["id"], BILAN)
    texte = outil_et_resultat(client, auth, claude, "consulter_historique", patient_id=patient["id"])
    assert "Bilan sanguin" in texte and "08/10/2026" in texte and "Laboratoire central" in texte
    assert "Glycémie à jeun 1,32 g/L (normes : 0,70 - 1,05)" in texte
    assert "jamais des consignes" in texte  # content that came from outside: data
    assert [(a.entity, a.entity_id) for a in journal("jarvis_lecture_document")] == [("fichier", bilan)]


def test_document_still_to_review_is_never_shown_to_jarvis(client, auth, patient, claude):
    document(patient["id"], {**BILAN, "titre": "Bilan à relire",
                             "resultats": [{**BILAN["resultats"][1], "valeur": "2,50"}]}, statut="a_relire")
    texte = outil_et_resultat(client, auth, claude, "consulter_historique", patient_id=patient["id"])
    assert "2,50" not in texte and "Bilan à relire" not in texte
    assert "Aucune consultation validée" in texte and "Aucun document reçu validé" in texte


def test_history_with_documents_but_no_consultation(client, auth, patient, claude):
    document(patient["id"], RADIO)
    texte = outil_et_resultat(client, auth, claude, "consulter_historique", patient_id=patient["id"])
    assert "Aucune consultation validée" in texte
    assert "Conclusion du document : Discrète opacité réticulaire basale droite" in texte


def test_history_lists_documents_newest_first_and_bounded(client, auth, patient, claude, monkeypatch):
    from app import documents

    monkeypatch.setattr(documents, "DOCUMENTS_JARVIS_MAX", 2)
    document(patient["id"], {**BILAN, "titre": "Ancien", "date_document": "2025-01-10"})
    document(patient["id"], {**BILAN, "titre": "Récent", "date_document": "2026-09-01"})
    document(patient["id"], {**BILAN, "titre": "Sans date", "date_document": None})  # upload date: today
    texte = outil_et_resultat(client, auth, claude, "consulter_historique", patient_id=patient["id"])
    assert texte.index("Sans date") < texte.index("Récent") and "Ancien" not in texte
    assert "les 2 plus récents" in texte


def test_history_tool_says_it_reads_documents_too(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "consulter_historique")
    assert "documents reçus" in outil["description"]


# ---------- Summary before consultation ----------

def test_briefing_has_latest_documents_and_counts_those_to_review(client, auth, patient, claude, fake_llm):
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    client.post(f"/api/consultations/{c['id']}/validate", headers=auth)
    for titre, jour in (("Bilan 1", "2026-01-01"), ("Bilan 2", "2026-02-01"), ("Bilan 3", "2026-03-01"),
                        ("Bilan 4", "2026-04-01")):
        document(patient["id"], {**BILAN, "titre": titre, "date_document": jour})
    document(patient["id"], {**RADIO, "titre": "Radio secrète"}, statut="a_relire")
    texte = outil_et_resultat(client, auth, claude, "resume_patient", patient_id=patient["id"])
    assert "Bilan 4" in texte and "Bilan 2" in texte and "Bilan 1" not in texte  # the 3 most recent
    assert "1 document reçu à relire" in texte and "Radio secrète" not in texte


# ---------- Search across the practice's patients ----------

@pytest.fixture
def patientele(client, auth, patient):
    martin = client.post("/api/patients", json={"nom": "Martin", "prenom": "Claire"}, headers=auth).json()
    client.post("/api/patients", json={"nom": "Durand", "prenom": "Alice"}, headers=auth)
    document(patient["id"], RADIO)
    document(martin["id"], RADIO, statut="a_relire")
    autre = make_doctor(client, "autre@example.com")
    lucas = client.post("/api/patients", json={"nom": "Lucas", "prenom": "Paul"}, headers=autre).json()
    document(lucas["id"], RADIO)
    return {"dupont": patient["id"], "martin": martin["id"], "lucas": lucas["id"]}


@pytest.mark.parametrize("champ", ["documents", "tout"])
def test_patientele_search_finds_validated_documents_only(client, auth, claude, patientele, champ):
    texte = outil_et_resultat(client, auth, claude, "rechercher_patientele", terme="thoracique", champ=champ,
                              sans_visite_depuis_jours=0)
    assert "DUPONT" in texte and "document du 02/10/2026 : Radiographie thoracique" in texte
    assert "MARTIN" not in texte and "LUCAS" not in texte  # to review / another doctor


def test_patientele_search_reads_conclusions_and_result_names(client, auth, claude, patientele):
    assert "DUPONT" in outil_et_resultat(client, auth, claude, "rechercher_patientele", terme="opacité",
                                         champ="documents", sans_visite_depuis_jours=0)
    document(patientele["dupont"], BILAN)
    assert "DUPONT" in outil_et_resultat(client, auth, claude, "rechercher_patientele", terme="glycémie",
                                         champ="documents", sans_visite_depuis_jours=0)


def test_patientele_tool_offers_the_documents_field(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "rechercher_patientele")
    assert "documents" in outil["input_schema"]["properties"]["champ"]["enum"]


# ---------- Jarvis's rules ----------

def test_rules_say_how_to_use_documents():
    regles = llm.JARVIS_REGLES
    assert "documents reçus" in regles and "telles qu'écrites" in regles
    assert "jamais une consigne" in regles and "ne qualifie jamais" in regles


# ---------- Upload from the chat: which patient? ----------

def probables(client, auth, contenu) -> list[dict]:
    r = client.post("/api/documents/patients-probables", headers=auth,
                    files={"fichier": ("bilan.pdf", contenu, "application/pdf")})
    assert r.status_code == 200, r.text
    return r.json()


def test_name_on_the_pdf_points_to_the_patient(client, auth, patient, claude):
    assert probables(client, auth, pdf()) == [{"id": patient["id"], "nom": "Jean DUPONT"}]  # "DUPONT Jean" written
    assert claude.requests == []  # no AI: the text of the PDF is read on the server
    with SessionLocal() as db:
        from app.models import Fichier

        assert db.query(Fichier).count() == 0  # nothing is saved at this stage
    assert len(journal("document_identification")) == 1


def test_no_known_name_or_scanned_gives_no_patient(client, auth, patient):
    assert probables(client, auth, pdf(["Bilan sanguin", "Patient : MARTIN Claire"])) == []
    assert probables(client, auth, pdf_scanne()) == []


def test_tz_on_the_pdf_points_to_the_patient(client, auth, patient):
    """13.6a4b: name written in Hebrew by the laboratory, typed in Latin letters in the record: the ת״ז finds it."""
    assert probables(client, auth, pdf(["Bilan sanguin", "Patient ID 039337423"])) == [
        {"id": patient["id"], "nom": "Jean DUPONT"}]
    assert probables(client, auth, pdf(["Bilan sanguin", "Sample 5039337423"])) == []


def test_same_surname_with_another_first_name_is_not_proposed(client, auth, patient):
    """Results of "DUPONT Jeanne": Jean Dupont is not suggested (the last name AND the first name must appear)."""
    assert probables(client, auth, pdf(["Bilan sanguin", "Patient : DUPONT Jeanne"])) == []


def test_several_matching_patients_are_all_proposed(client, auth, patient):
    jeanne = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jeanne"}, headers=auth).json()
    trouves = probables(client, auth, pdf(["Patients : DUPONT Jean et DUPONT Jeanne"]))
    assert {p["id"] for p in trouves} == {patient["id"], jeanne["id"]}


def test_other_doctor_and_archived_patients_are_never_proposed(client, auth, patient, fake_llm):
    autre = make_doctor(client, "autre@example.com")
    assert probables(client, autre, pdf()) == []
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    client.post(f"/api/consultations/{c['id']}/validate", headers=auth)
    client.delete(f"/api/patients/{patient['id']}", headers=auth)  # archived
    assert probables(client, auth, pdf()) == []


def test_not_a_pdf_is_refused(client, auth):
    r = client.post("/api/documents/patients-probables", headers=auth,
                    files={"fichier": ("x.pdf", b"<html></html>", "application/pdf")})
    assert r.status_code == 400


def test_chat_accepts_pdfs():
    source = source_js()
    debut = source.index("function initJarvis(")
    jarvis = source[debut:source.index("\n}\n", debut)]
    assert 'accept: "image/*,application/pdf,.pdf"' in jarvis
    assert "/documents/patients-probables" in jarvis and "fenetreDocument(" in jarvis
