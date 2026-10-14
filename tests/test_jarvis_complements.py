"""Étape 10.4 : Jarvis ajoute un complément daté à une consultation VALIDÉE (« la radio de Dupont est normale »).

Mêmes règles que le bouton « Ajouter le complément » (7.1) : jamais sur un brouillon, texte validé jamais réécrit,
4 000 caractères et 50 compléments au plus. consultation_id = 0 : la dernière consultation validée du patient.
"""

import pytest

from tests.conftest import TEXTE, make_doctor
from tests.test_jarvis import appel_outil, chat, jarvis_appelle, journal, tour_outils, tour_texte
from tests.test_jarvis_patients import resultat_outil

RADIO = "Radio du thorax du 15/10 : normale."


def consultation(client, auth, patient_id, valider=True) -> int:
    cid = client.post(f"/api/patients/{patient_id}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    if valider:
        client.post(f"/api/consultations/{cid}/validate", headers=auth)
    return cid


def lire(client, auth, cid) -> dict:
    return client.get(f"/api/consultations/{cid}", headers=auth).json()


def echec(client, auth, claude, **arguments):
    claude.replies += [tour_outils(appel_outil("ajouter_complement", **arguments)), tour_texte("Impossible.")]
    chat(client, auth, "Ajoute-le")
    return resultat_outil(claude)


@pytest.fixture
def deux_validees(client, auth, patient, fake_llm) -> tuple[int, int]:
    return consultation(client, auth, patient["id"]), consultation(client, auth, patient["id"])


def test_tool_is_offered_and_strict(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "ajouter_complement")
    assert outil["strict"] is True and set(outil["input_schema"]["required"]) == {"patient_id", "consultation_id", "texte"}


def test_complement_goes_to_the_latest_validated_consultation(client, auth, patient, deux_validees, claude):
    ancienne, recente = deux_validees
    avant = lire(client, auth, recente)
    jarvis_appelle(claude, "ajouter_complement", patient_id=patient["id"], consultation_id=0, texte=RADIO)
    r = chat(client, auth, "Ajoute à la dernière consultation de Dupont que la radio est normale")
    apres = lire(client, auth, recente)
    assert [x["texte"] for x in apres["complements"]] == [RADIO] and lire(client, auth, ancienne)["complements"] == []
    assert apres["compte_rendu"] == avant["compte_rendu"] and apres["ordonnance"] == avant["ordonnance"]
    assert r["action"] == "ajouter_complement"
    assert r["payload"] == {"patient_id": patient["id"], "consultation_id": recente, "texte": RADIO}
    assert ("jarvis_complement", "consultation", recente) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_complement_on_a_given_consultation(client, auth, patient, deux_validees, claude):
    ancienne, _ = deux_validees
    jarvis_appelle(claude, "ajouter_complement", patient_id=patient["id"], consultation_id=ancienne, texte=RADIO)
    chat(client, auth, "Ajoute-le à la consultation n°1")
    assert [x["texte"] for x in lire(client, auth, ancienne)["complements"]] == [RADIO]


def test_draft_is_refused(client, auth, patient, fake_llm, claude):
    brouillon = consultation(client, auth, patient["id"], valider=False)
    retour = echec(client, auth, claude, patient_id=patient["id"], consultation_id=brouillon, texte=RADIO)
    assert retour["is_error"] and "brouillon" in retour["content"] and lire(client, auth, brouillon)["complements"] == []


def test_no_validated_consultation(client, auth, patient, fake_llm, claude):
    consultation(client, auth, patient["id"], valider=False)
    retour = echec(client, auth, claude, patient_id=patient["id"], consultation_id=0, texte=RADIO)
    assert retour["is_error"] and "validée" in retour["content"]


def test_consultation_of_another_patient_is_refused(client, auth, patient, deux_validees, claude):
    autre = client.post("/api/patients", json={"nom": "Martin", "prenom": "Paul"}, headers=auth).json()
    _, recente = deux_validees
    retour = echec(client, auth, claude, patient_id=autre["id"], consultation_id=recente, texte=RADIO)
    assert retour["is_error"] and lire(client, auth, recente)["complements"] == []


def test_archived_consultation_is_refused(client, auth, patient, deux_validees, claude):
    _, recente = deux_validees
    client.delete(f"/api/consultations/{recente}", headers=auth)  # validée → archivée
    retour = echec(client, auth, claude, patient_id=patient["id"], consultation_id=recente, texte=RADIO)
    assert retour["is_error"]


@pytest.mark.parametrize("texte", ["", "   ", "x" * 4001], ids=["vide", "espaces", "trop_long"])
def test_text_is_checked(client, auth, patient, deux_validees, claude, texte):
    retour = echec(client, auth, claude, patient_id=patient["id"], consultation_id=0, texte=texte)
    assert retour["is_error"] and lire(client, auth, deux_validees[1])["complements"] == []


def test_complements_are_capped(client, auth, patient, deux_validees, claude, monkeypatch):
    from app.routers import consultations

    monkeypatch.setattr(consultations, "COMPLEMENTS_MAX", 0)
    assert echec(client, auth, claude, patient_id=patient["id"], consultation_id=0, texte=RADIO)["is_error"]


def test_other_doctor_is_refused(client, patient, deux_validees, claude):
    pirate = make_doctor(client, "pirate@example.com")
    retour = echec(client, pirate, claude, patient_id=patient["id"], consultation_id=0, texte=RADIO)
    assert retour["is_error"] and "Dupont" not in retour["content"]
