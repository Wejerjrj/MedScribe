"""Étape 7.3 : les certificats et courriers rédigés par Jarvis se téléchargent en PDF (même en-tête que les autres PDF :
cabinet du médecin, patient, mention de l'assistance d'une IA). Le texte vient du navigateur (relu, éventuellement
corrigé par le médecin) ; le patient est toujours vérifié côté serveur."""

import pytest

from app import pdf
from tests.conftest import TEXTE, make_doctor
from tests.test_jarvis import appel_outil, chat, journal, tour_outils, tour_texte

CERTIFICAT = "Je soussigné(e), Docteur Test Docteur, certifie avoir examiné Léa Durand.\nFait à Paris, le 13/10/2026."


@pytest.fixture
def lea(client, auth) -> dict:
    return client.post("/api/patients", json={"nom": "Durand", "prenom": "Léa", "date_naissance": "2015-03-02"},
                       headers=auth).json()


@pytest.fixture
def textes(monkeypatch) -> list[str]:
    """Textes écrits dans le PDF (sans les marques d'isolement, retirées avant l'écriture : étape 11.8g-3)."""
    vus = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: vus.append(pdf._sans_marques(text)) or original(text, style))
    return vus


def telecharger(client, auth, **corps):
    return client.post("/api/copilot/document/pdf", headers=auth,
                       json={"titre": "Certificat médical", "contenu": CERTIFICAT, **corps})


# ---------- Jarvis : le document est rattaché à un patient vérifié ----------

def test_jarvis_document_carries_the_checked_patient(client, auth, lea, claude):
    claude.replies.append(tour_outils(appel_outil("rediger_document", titre_document="Certificat",
                                                  contenu_redige=CERTIFICAT, patient_id=lea["id"])))
    r = chat(client, auth, "Certificat de sport pour Léa Durand")
    assert r["status"] == "document" and r["payload"]["patient_id"] == lea["id"]
    assert ("jarvis_rediger_document", "patient", lea["id"]) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_jarvis_document_without_patient(client, auth, claude):
    claude.replies.append(tour_outils(appel_outil("rediger_document", titre_document="Courrier",
                                                  contenu_redige="Cher confrère,", patient_id=0)))
    r = chat(client, auth, "Rédige un courrier type")
    assert r["status"] == "document" and r["payload"]["patient_id"] is None


def test_jarvis_cannot_write_a_document_for_another_doctors_patient(client, lea, claude):
    pirate = make_doctor(client, "pirate@example.com")
    claude.replies += [tour_outils(appel_outil("rediger_document", titre_document="Certificat",
                                               contenu_redige=CERTIFICAT, patient_id=lea["id"])),
                       tour_texte("Je ne trouve pas ce patient.")]
    r = chat(client, pirate, "Certificat pour le patient 1")
    assert r["status"] == "chat"  # aucun document rendu
    resultat = claude.last["body"]["messages"][-1]["content"][0]
    assert resultat["is_error"] and "Durand" not in resultat["content"]


def test_document_tool_asks_for_the_patient_and_not_to_repeat_the_letterhead(client, auth, claude):
    claude.replies.append(tour_texte("OK"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "rediger_document")
    assert "patient_id" in outil["input_schema"]["required"]
    assert "en-tête" in outil["description"]


# ---------- PDF ----------

def test_document_pdf_has_letterhead_patient_and_ai_notice(client, auth, lea, textes):
    r = telecharger(client, auth, patient_id=lea["id"])
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    tout = "\n".join(textes)
    for attendu in ("Dr Test Docteur", "12 rue Rothschild, 6688101 Tel-Aviv", "DURAND Léa", "02/03/2015",
                    "Certificat médical", "certifie avoir examiné Léa Durand", "assistance d'une IA"):
        assert attendu in tout
    assert "ordonnance" not in tout.lower()  # mention propre aux ordonnances


def test_document_pdf_is_traced_without_content(client, auth, lea):
    telecharger(client, auth, patient_id=lea["id"])
    assert ("pdf_document", "patient", lea["id"]) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_document_pdf_without_patient(client, auth, textes):
    assert telecharger(client, auth).status_code == 200
    assert not any(t.startswith("Patient :") for t in textes)


def test_document_pdf_for_another_doctors_patient_is_404(client, lea):
    pirate = make_doctor(client, "pirate@example.com")
    assert telecharger(client, pirate, patient_id=lea["id"]).status_code == 404


def test_document_pdf_for_archived_patient_is_404(client, auth, lea, fake_llm):
    cid = client.post(f"/api/patients/{lea['id']}/consultations/text", json={**TEXTE, "consentement": "Léa Durand"},
                      headers=auth).json()["id"]
    client.post(f"/api/consultations/{cid}/validate", headers=auth)
    assert client.delete(f"/api/patients/{lea['id']}", headers=auth).json() == {"resultat": "archive"}
    assert telecharger(client, auth, patient_id=lea["id"]).status_code == 404


@pytest.mark.parametrize("corps", [{"contenu": ""}, {"contenu": "x" * 20001}, {"titre": ""}, {"titre": "x" * 201}],
                         ids=["vide", "trop_long", "sans_titre", "titre_trop_long"])
def test_document_pdf_checks_its_input(client, auth, corps):
    assert telecharger(client, auth, **corps).status_code == 422


def test_document_pdf_requires_login(client):
    assert client.post("/api/copilot/document/pdf", json={"titre": "T", "contenu": "C"}).status_code == 401
