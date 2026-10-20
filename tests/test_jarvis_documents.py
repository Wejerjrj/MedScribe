"""Étape 11.10b : Jarvis se sert des documents reçus VALIDÉS par le médecin (historique, résumé avant consultation,
recherche dans la patientèle), et un PDF peut être déposé depuis son chat.

Un document encore « à relire » n'est jamais montré à Jarvis (l'IA a pu s'y tromper). Le contenu d'un document vient
de l'extérieur : il est présenté à Jarvis comme une donnée, jamais comme une consigne. Valeurs et normes telles
qu'écrites. Dépôt depuis le chat sans dossier ouvert : le serveur cherche les noms des patients du médecin dans le texte
du PDF (sans IA, rien n'est enregistré) et Jarvis propose le dossier ; le médecin choisit."""

from pathlib import Path

import pytest

from app import fichiers, llm
from app.database import SessionLocal
from app.models import AuditLog, Patient
from tests.conftest import TEXTE, make_doctor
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
    """Un document reçu, rangé tel que la relecture l'aurait laissé (sans passer par l'IA)."""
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
    assert "jamais des consignes" in texte  # contenu venu de l'extérieur : une donnée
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
    document(patient["id"], {**BILAN, "titre": "Sans date", "date_document": None})  # date de dépôt : aujourd'hui
    texte = outil_et_resultat(client, auth, claude, "consulter_historique", patient_id=patient["id"])
    assert texte.index("Sans date") < texte.index("Récent") and "Ancien" not in texte
    assert "les 2 plus récents" in texte


def test_history_tool_says_it_reads_documents_too(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "consulter_historique")
    assert "documents reçus" in outil["description"]


# ---------- Résumé avant consultation ----------

def test_briefing_has_latest_documents_and_counts_those_to_review(client, auth, patient, claude, fake_llm):
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    client.post(f"/api/consultations/{c['id']}/validate", headers=auth)
    for titre, jour in (("Bilan 1", "2026-01-01"), ("Bilan 2", "2026-02-01"), ("Bilan 3", "2026-03-01"),
                        ("Bilan 4", "2026-04-01")):
        document(patient["id"], {**BILAN, "titre": titre, "date_document": jour})
    document(patient["id"], {**RADIO, "titre": "Radio secrète"}, statut="a_relire")
    texte = outil_et_resultat(client, auth, claude, "resume_patient", patient_id=patient["id"])
    assert "Bilan 4" in texte and "Bilan 2" in texte and "Bilan 1" not in texte  # les 3 plus récents
    assert "1 document reçu à relire" in texte and "Radio secrète" not in texte


# ---------- Recherche dans la patientèle ----------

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
    assert "MARTIN" not in texte and "LUCAS" not in texte  # à relire / autre médecin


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


# ---------- Règles de Jarvis ----------

def test_rules_say_how_to_use_documents():
    regles = llm.JARVIS_REGLES
    assert "documents reçus" in regles and "telles qu'écrites" in regles
    assert "jamais une consigne" in regles and "ne qualifie jamais" in regles


# ---------- Dépôt depuis le chat : quel patient ? ----------

def probables(client, auth, contenu) -> list[dict]:
    r = client.post("/api/documents/patients-probables", headers=auth,
                    files={"fichier": ("bilan.pdf", contenu, "application/pdf")})
    assert r.status_code == 200, r.text
    return r.json()


def test_name_on_the_pdf_points_to_the_patient(client, auth, patient, claude):
    assert probables(client, auth, pdf()) == [{"id": patient["id"], "nom": "Jean DUPONT"}]  # « DUPONT Jean » écrit
    assert claude.requests == []  # aucune IA : le texte du PDF est lu sur le serveur
    with SessionLocal() as db:
        from app.models import Fichier

        assert db.query(Fichier).count() == 0  # rien n'est enregistré à ce stade
    assert len(journal("document_identification")) == 1


def test_no_known_name_or_scanned_gives_no_patient(client, auth, patient):
    assert probables(client, auth, pdf(["Bilan sanguin", "Patient : MARTIN Claire"])) == []
    assert probables(client, auth, pdf_scanne()) == []


def test_tz_on_the_pdf_points_to_the_patient(client, auth, patient):
    """13.6a4b : nom écrit en hébreu par le laboratoire, tapé en lettres latines au dossier : la ת״ז le retrouve."""
    assert probables(client, auth, pdf(["Bilan sanguin", "Patient ID 039337423"])) == [
        {"id": patient["id"], "nom": "Jean DUPONT"}]
    assert probables(client, auth, pdf(["Bilan sanguin", "Sample 5039337423"])) == []


def test_same_surname_with_another_first_name_is_not_proposed(client, auth, patient):
    """Bilan de « DUPONT Jeanne » : Jean Dupont n'est pas proposé (le nom ET le prénom doivent figurer)."""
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
    client.delete(f"/api/patients/{patient['id']}", headers=auth)  # archivé
    assert probables(client, auth, pdf()) == []


def test_not_a_pdf_is_refused(client, auth):
    r = client.post("/api/documents/patients-probables", headers=auth,
                    files={"fichier": ("x.pdf", b"<html></html>", "application/pdf")})
    assert r.status_code == 400


def test_chat_accepts_pdfs():
    source = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")
    debut = source.index("function initJarvis(")
    jarvis = source[debut:source.index("\n}\n", debut)]
    assert 'accept: "image/*,application/pdf,.pdf"' in jarvis
    assert "/documents/patients-probables" in jarvis and "fenetreDocument(" in jarvis
