"""Étape 7.1 : une consultation validée reste verrouillée, mais le médecin peut y AJOUTER des compléments datés
(informations apprises après la consultation). Le texte validé n'est jamais modifié ; un complément ne se modifie ni
ne se supprime (une erreur se corrige par un nouveau complément)."""

import sqlite3

import pytest

from app import pdf
from tests.conftest import TEXTE, make_doctor
from tests.test_jarvis import chat, historique_renvoye, jarvis_appelle

AJOUT = "Résultat de la radio reçu : pas de foyer pulmonaire."


def consultation(client, auth, patient_id, valider=True) -> int:
    cid = client.post(f"/api/patients/{patient_id}/consultations/text", json=TEXTE,
                      headers=auth).json()["id"]
    if valider:
        client.post(f"/api/consultations/{cid}/validate", headers=auth)
    return cid


def completer(client, auth, cid, texte=AJOUT):
    return client.post(f"/api/consultations/{cid}/complements", json={"texte": texte}, headers=auth)


@pytest.fixture
def validee(client, auth, patient, fake_llm) -> int:
    return consultation(client, auth, patient["id"])


def test_complement_is_added_without_touching_the_validated_report(client, auth, validee):
    avant = client.get(f"/api/consultations/{validee}", headers=auth).json()
    assert avant["complements"] == []
    r = completer(client, auth, validee)
    assert r.status_code == 201, r.text
    apres = client.get(f"/api/consultations/{validee}", headers=auth).json()
    assert [c["texte"] for c in apres["complements"]] == [AJOUT] and apres["complements"][0]["date"]
    assert apres["compte_rendu"] == avant["compte_rendu"] and apres["ordonnance"] == avant["ordonnance"]
    assert apres["status"] == "validated" and apres["validated_at"] == avant["validated_at"]


def test_complements_accumulate_in_order(client, auth, validee):
    completer(client, auth, validee, "Premier ajout.")
    r = completer(client, auth, validee, "  Correction du premier ajout : c'était le 12/10.  ")
    assert [c["texte"] for c in r.json()["complements"]] == [
        "Premier ajout.", "Correction du premier ajout : c'était le 12/10."]  # espaces retirés


def test_validated_report_itself_stays_locked(client, auth, validee):
    c = client.get(f"/api/consultations/{validee}", headers=auth).json()
    r = client.patch(f"/api/consultations/{validee}", headers=auth,
                     json={"compte_rendu": c["compte_rendu"], "ordonnance": c["ordonnance"]})
    assert r.status_code == 409


def test_complement_refused_on_a_draft(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"], valider=False)
    r = completer(client, auth, cid)
    assert r.status_code == 409 and "brouillon" in r.json()["detail"]


@pytest.mark.parametrize("texte", ["", "   ", "x" * 4001], ids=["vide", "espaces", "trop_long"])
def test_complement_text_is_checked(client, auth, validee, texte):
    assert completer(client, auth, validee, texte).status_code == 422


def test_complements_are_capped(client, auth, validee, monkeypatch):
    from app.routers import consultations

    monkeypatch.setattr(consultations, "COMPLEMENTS_MAX", 2)
    assert completer(client, auth, validee).status_code == 201
    assert completer(client, auth, validee).status_code == 201
    assert completer(client, auth, validee).status_code == 409


def test_complement_on_another_doctors_consultation_is_404(client, validee):
    pirate = make_doctor(client, "pirate@example.com")
    assert completer(client, pirate, validee).status_code == 404
    assert completer(client, pirate, 9999).status_code == 404


def test_complement_on_archived_consultation_is_404(client, auth, validee):
    client.delete(f"/api/consultations/{validee}", headers=auth)  # validée → archivée
    assert completer(client, auth, validee).status_code == 404


def test_complement_is_traced_and_encrypted(client, auth, validee):
    completer(client, auth, validee)
    journal = client.get("/api/audit", headers=auth).json()
    assert ("complement", "consultation", validee) in [(a["action"], a["entity"], a["entity_id"]) for a in journal]
    from app.database import engine

    stocke = sqlite3.connect(engine.url.database).execute("select complements from consultations").fetchone()[0]
    assert "radio" not in stocke  # chiffré au repos


def test_complements_appear_in_the_report_pdf_only(client, auth, validee, monkeypatch):
    textes = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: textes.append(pdf._sans_marques(text)) or original(text, style))
    completer(client, auth, validee)

    assert client.get(f"/api/consultations/{validee}/pdf?kind=cr", headers=auth).status_code == 200
    assert "Compléments ajoutés après validation" in textes and any(AJOUT in t for t in textes)
    textes.clear()
    # L'ordonnance a été remise au patient le jour de la consultation : un complément ne la modifie pas.
    client.get(f"/api/consultations/{validee}/pdf?kind=ordonnance", headers=auth)
    assert not any(AJOUT in t for t in textes)


def test_report_pdf_without_complement_has_no_complement_section(client, auth, validee, monkeypatch):
    textes = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: textes.append(pdf._sans_marques(text)) or original(text, style))
    client.get(f"/api/consultations/{validee}/pdf?kind=cr", headers=auth)
    assert "Compléments ajoutés après validation" not in textes


def test_jarvis_history_includes_complements(client, auth, patient, validee, claude):
    completer(client, auth, validee)
    jarvis_appelle(claude, "consulter_historique", patient_id=patient["id"])
    chat(client, auth, "Qu'a donné la radio ?")
    texte = historique_renvoye(claude)["content"]
    assert "Complément du " in texte and AJOUT in texte


def test_export_includes_complements(client, auth, patient, validee):
    completer(client, auth, validee)
    export = client.get(f"/api/patients/{patient['id']}/export", headers=auth).json()
    assert export["consultations"][0]["complements"][0]["texte"] == AJOUT
