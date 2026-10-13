"""Conservation du dossier médical : ce qui a été validé est archivé (masqué, restaurable), jamais effacé."""

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Consultation, Patient
from tests.conftest import THINK, TRANSCRIPTION, make_doctor


def consultation(client, auth, patient_id, valider=True) -> int:
    cid = client.post(f"/api/patients/{patient_id}/consultations/text", json={"transcription": TRANSCRIPTION},
                      headers=auth).json()["id"]
    if valider:
        client.post(f"/api/consultations/{cid}/validate", headers=auth)
    return cid


def archives(client, auth):
    return client.get("/api/patients/archives", headers=auth).json()


def actions(client, auth):
    return [(a["action"], a["entity"], a["entity_id"]) for a in client.get("/api/audit", headers=auth).json()]


def test_validated_consultation_is_archived_not_deleted(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    assert client.delete(f"/api/consultations/{cid}", headers=auth).json() == {"resultat": "archive"}
    assert client.get(f"/api/consultations/{cid}", headers=auth).status_code == 404  # masquée
    assert client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"] == []
    with SessionLocal() as db:
        assert db.get(Consultation, cid) is not None  # mais conservée
    assert [c["id"] for c in archives(client, auth)["consultations"]] == [cid]
    assert ("archive", "consultation", cid) in actions(client, auth)


def test_archived_consultation_can_be_restored(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    client.delete(f"/api/consultations/{cid}", headers=auth)
    r = client.post(f"/api/consultations/{cid}/restore", headers=auth)
    assert r.status_code == 200 and r.json()["status"] == "validated"
    assert client.get(f"/api/consultations/{cid}", headers=auth).status_code == 200
    assert archives(client, auth)["consultations"] == []
    assert ("restore", "consultation", cid) in actions(client, auth)
    assert client.post(f"/api/consultations/{cid}/restore", headers=auth).status_code == 404  # déjà active


def test_draft_is_really_deleted(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"], valider=False)
    assert client.delete(f"/api/consultations/{cid}", headers=auth).json() == {"resultat": "supprime"}
    with SessionLocal() as db:
        assert db.get(Consultation, cid) is None  # texte de l'IA non validé : rien à conserver
    assert archives(client, auth)["consultations"] == []


def test_patient_with_validated_record_is_archived(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    pid = patient["id"]
    assert client.delete(f"/api/patients/{pid}", headers=auth).json() == {"resultat": "archive"}
    assert client.get(f"/api/patients/{pid}", headers=auth).status_code == 404
    assert client.get("/api/patients", headers=auth).json() == []
    assert client.get("/api/patients", params={"q": "Dupont"}, headers=auth).json() == []
    assert client.get(f"/api/consultations/{cid}", headers=auth).status_code == 404  # son dossier aussi
    assert client.post(f"/api/patients/{pid}/consultations/text", json={"transcription": TRANSCRIPTION},
                       headers=auth).status_code == 404  # plus de nouvelle consultation sur un patient archivé
    with SessionLocal() as db:
        assert db.get(Patient, pid) is not None and db.get(Consultation, cid) is not None
    assert [p["id"] for p in archives(client, auth)["patients"]] == [pid]


def test_archived_patient_can_be_restored_with_its_record(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    pid = patient["id"]
    client.delete(f"/api/patients/{pid}", headers=auth)
    assert client.post(f"/api/patients/{pid}/restore", headers=auth).json()["nom"] == "Dupont"
    assert [c["id"] for c in client.get(f"/api/patients/{pid}", headers=auth).json()["consultations"]] == [cid]
    assert ("restore", "patient", pid) in actions(client, auth)


def test_patient_without_validated_record_is_deleted(client, auth, patient, fake_llm):
    consultation(client, auth, patient["id"], valider=False)
    assert client.delete(f"/api/patients/{patient['id']}", headers=auth).json() == {"resultat": "supprime"}
    with SessionLocal() as db:
        assert db.scalars(select(Patient)).all() == [] and db.scalars(select(Consultation)).all() == []


def test_archives_are_private_to_each_doctor(client, auth, patient, fake_llm):
    cid = consultation(client, auth, patient["id"])
    client.delete(f"/api/consultations/{cid}", headers=auth)
    client.delete(f"/api/patients/{patient['id']}", headers=auth)
    autre = make_doctor(client, "autre@example.com")
    assert archives(client, autre) == {"patients": [], "consultations": []}
    assert client.post(f"/api/patients/{patient['id']}/restore", headers=autre).status_code == 404
    assert client.post(f"/api/consultations/{cid}/restore", headers=autre).status_code == 404


def test_portability_export_includes_archived_consultations(client, auth, patient, fake_llm):
    """RGPD art. 20 : l'export du dossier contient aussi les consultations archivées (elles restent ses données)."""
    cid = consultation(client, auth, patient["id"])
    client.delete(f"/api/consultations/{cid}", headers=auth)
    export = client.get(f"/api/patients/{patient['id']}/export", headers=auth).json()
    assert [c["id"] for c in export["consultations"]] == [cid]


def test_jarvis_ignores_archived_patients_and_consultations(client, auth, patient, fake_llm, claude):
    cid = consultation(client, auth, patient["id"])
    client.delete(f"/api/consultations/{cid}", headers=auth)
    claude.replies += [
        {"content": [THINK, {"type": "tool_use", "id": "tu_1", "name": "consulter_historique",
                             "input": {"patient_id": patient["id"]}}], "stop_reason": "tool_use"},
        {"content": [THINK, {"type": "text", "text": "Rien."}], "stop_reason": "end_turn"},
    ]
    client.post("/api/copilot/chat", json={"message": "Historique ?"}, headers=auth)
    assert "Aucune consultation validée" in claude.last["body"]["messages"][-1]["content"][0]["content"]

    client.delete(f"/api/patients/{patient['id']}", headers=auth)
    claude.replies += [
        {"content": [THINK, {"type": "tool_use", "id": "tu_2", "name": "rechercher_patient_par_nom",
                             "input": {"recherche": "Dupont"}}], "stop_reason": "tool_use"},
        {"content": [THINK, {"type": "text", "text": "Introuvable."}], "stop_reason": "end_turn"},
    ]
    client.post("/api/copilot/chat", json={"message": "Trouve Dupont"}, headers=auth)
    assert "Aucun patient" in claude.last["body"]["messages"][-1]["content"][0]["content"]
