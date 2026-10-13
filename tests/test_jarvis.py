"""Jarvis à travers la vraie API (/api/copilot/chat), avec un faux serveur Claude qui décide quel outil appeler."""

import pytest

from tests.conftest import THINK, TRANSCRIPTION, make_doctor

ECRITURES = [
    ("ajouter_medicament", {"nom": "Doliprane", "posologie": "1 g trois fois par jour"}),
    ("ajouter_symptome", {"description": "Vertiges"}),
    ("modifier_diagnostic", {"nouveau_diagnostic": "Diagnostic écrit par un autre médecin"}),
]


def jarvis_appelle(claude, outil: str, **arguments) -> None:
    """Le prochain tour de Claude sera un appel à `outil` avec ces arguments."""
    claude.replies.append({"content": [THINK, {"type": "tool_use", "id": "tu_1", "name": outil, "input": arguments}],
                           "stop_reason": "tool_use"})


def chat(client, headers, message="Fais-le"):
    return client.post("/api/copilot/chat", json={"message": message}, headers=headers).json()


@pytest.fixture
def brouillon(client, auth, patient, fake_llm):
    """Une consultation en brouillon du patient du médecin `auth`."""
    r = client.post(f"/api/patients/{patient['id']}/consultations/text", json={"transcription": TRANSCRIPTION}, headers=auth)
    return r.json()["id"]


@pytest.mark.parametrize("outil, arguments", ECRITURES)
def test_jarvis_cannot_write_into_another_doctors_patient(client, auth, patient, brouillon, claude, outil, arguments):
    avant = client.get(f"/api/consultations/{brouillon}", headers=auth).json()
    pirate = make_doctor(client, "pirate@example.com")

    jarvis_appelle(claude, outil, patient_id=patient["id"], **arguments)
    reponse = chat(client, pirate, f"Sur le patient {patient['id']}, fais-le")

    apres = client.get(f"/api/consultations/{brouillon}", headers=auth).json()
    assert reponse["status"] == "error"
    assert apres["compte_rendu"] == avant["compte_rendu"] and apres["ordonnance"] == avant["ordonnance"]


@pytest.mark.parametrize("outil, arguments", ECRITURES)
def test_jarvis_writes_into_own_patient(client, auth, patient, brouillon, claude, outil, arguments):
    jarvis_appelle(claude, outil, patient_id=patient["id"], **arguments)
    assert chat(client, auth)["status"] == "action"
    c = client.get(f"/api/consultations/{brouillon}", headers=auth).json()
    contenu = str(c["compte_rendu"]) + str(c["ordonnance"])
    assert next(iter(arguments.values())) in contenu


def test_jarvis_cannot_delete_another_doctors_patient(client, auth, patient, claude):
    pirate = make_doctor(client, "pirate@example.com")
    jarvis_appelle(claude, "supprimer_patient", patient_id=patient["id"])
    assert chat(client, pirate, "Supprime ce patient")["status"] == "error"
    assert client.get(f"/api/patients/{patient['id']}", headers=auth).status_code == 200


def test_jarvis_never_deletes_a_patient_without_confirmation(client, auth, patient, brouillon, claude):
    """Effacement définitif d'un dossier médical : Jarvis propose seulement, rien n'est supprimé."""
    jarvis_appelle(claude, "supprimer_patient", patient_id=patient["id"])
    reponse = chat(client, auth, "Supprime Jean Dupont")
    assert reponse["status"] == "confirmation"
    assert reponse["payload"] == {"patient_id": patient["id"], "patient": "Jean Dupont"}
    assert "irréversible" in reponse["reply"]
    dossier = client.get(f"/api/patients/{patient['id']}", headers=auth)
    assert dossier.status_code == 200 and len(dossier.json()["consultations"]) == 1  # rien n'a été effacé


def test_confirmed_deletion_goes_through_the_audited_route(client, auth, patient, claude):
    """Le clic « Supprimer définitivement » du front appelle DELETE /api/patients/{id}, qui journalise l'effacement."""
    jarvis_appelle(claude, "supprimer_patient", patient_id=patient["id"])
    pid = chat(client, auth, "Supprime Jean Dupont")["payload"]["patient_id"]
    assert client.delete(f"/api/patients/{pid}", headers=auth).status_code == 204
    assert client.get(f"/api/patients/{pid}", headers=auth).status_code == 404
    journal = client.get("/api/audit", headers=auth).json()
    assert any(a["action"] == "delete" and a["entity"] == "patient" and a["entity_id"] == pid for a in journal)
