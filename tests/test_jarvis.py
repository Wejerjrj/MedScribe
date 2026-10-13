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


def journal(client, headers):
    return client.get("/api/audit", headers=headers).json()


@pytest.mark.parametrize("outil, arguments", ECRITURES)
def test_jarvis_writes_are_traced_in_the_audit_log(client, auth, patient, brouillon, claude, outil, arguments):
    """Si une ordonnance est contestée, on doit savoir ce que Jarvis a écrit (et non le médecin), et quand."""
    jarvis_appelle(claude, outil, patient_id=patient["id"], **arguments)
    chat(client, auth)
    lignes = [a for a in journal(client, auth) if a["action"] == f"jarvis_{outil}"]
    assert len(lignes) == 1 and lignes[0]["entity"] == "consultation" and lignes[0]["entity_id"] == brouillon
    # Le journal ne contient jamais de contenu médical : ni le médicament, ni le symptôme, ni le diagnostic.
    assert next(iter(arguments.values())) not in str(journal(client, auth))


def test_jarvis_search_and_deletion_proposal_are_traced(client, auth, patient, claude):
    claude.replies.append({"content": [THINK, {"type": "tool_use", "id": "tu_1", "name": "rechercher_patient_par_nom",
                                               "input": {"recherche": "Dupont"}}], "stop_reason": "tool_use"})
    claude.replies.append({"content": [THINK, {"type": "text", "text": "J'ai trouvé Jean Dupont."}], "stop_reason": "end_turn"})
    chat(client, auth, "Trouve Dupont")
    jarvis_appelle(claude, "supprimer_patient", patient_id=patient["id"])
    chat(client, auth, "Supprime-le")
    actions = {(a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)}
    assert ("jarvis_recherche", "patient", None) in actions
    assert ("jarvis_propose_suppression", "patient", patient["id"]) in actions


def test_jarvis_cannot_modify_a_validated_consultation(client, auth, patient, brouillon, claude):
    """Une consultation validée est verrouillée : ni le médecin ni Jarvis ne peuvent plus la modifier."""
    client.post(f"/api/consultations/{brouillon}/validate", headers=auth)
    avant = client.get(f"/api/consultations/{brouillon}", headers=auth).json()
    jarvis_appelle(claude, "ajouter_medicament", patient_id=patient["id"], nom="Doliprane", posologie="1 g")
    assert chat(client, auth)["status"] == "error"
    apres = client.get(f"/api/consultations/{brouillon}", headers=auth).json()
    assert apres["ordonnance"] == avant["ordonnance"] and apres["status"] == "validated"
