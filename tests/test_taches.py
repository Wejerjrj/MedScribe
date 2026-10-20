"""Étape 10.9 : rappels et tâches du médecin (serveur).

Une tâche datée (« Rappeler M. Dupont pour ses résultats », vendredi), liée à un patient ou non, affichée sur l'accueil
à côté des rendez-vous et cochable. Les jours sont ceux du fuseau de l'appareil du médecin. Une tâche cochée reste
visible (barrée) jusqu'au lendemain : un clic par erreur se rattrape.
"""

import sqlite3
from datetime import datetime

import pytest

from app.config import FUSEAU
from app.routers import agenda
from tests.conftest import make_doctor

# 14/10/2026 est un mercredi.


def tache(client, auth, texte="Rappeler pour les résultats", echeance="2026-10-16", patient_id=None):
    corps = {"texte": texte, "echeance": echeance}
    if patient_id is not None:
        corps["patient_id"] = patient_id
    return client.post("/api/taches", json=corps, headers=auth)


def liste(client, auth, **params):
    return client.get("/api/taches", params=params, headers=auth).json()


@pytest.fixture(autouse=True)
def maintenant(monkeypatch):
    """Mercredi 14/10/2026, 12 h en Israël (modifiable dans un test)."""
    def regler(texte):
        instant = datetime.fromisoformat(texte).replace(tzinfo=FUSEAU)
        monkeypatch.setattr(agenda, "maintenant", lambda fuseau: instant.astimezone(fuseau))
    regler("2026-10-14T12:00")
    return regler


def test_create_a_task_linked_to_a_patient(client, auth, patient):
    r = tache(client, auth, patient_id=patient["id"])
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["texte"] == "Rappeler pour les résultats" and t["echeance"] == "2026-10-16"
    assert t["patient_id"] == patient["id"] and t["patient"] == "Jean DUPONT"
    assert t["faite"] is False and t["en_retard"] is False and t["libelle"] == "Vendredi 16 octobre"


def test_task_without_patient(client, auth):
    t = tache(client, auth, texte="Commander des abaisse-langues", echeance="2026-10-14").json()
    assert t["patient_id"] is None and t["patient"] is None and t["libelle"] == "Aujourd'hui"


def test_text_is_required_and_bounded(client, auth):
    assert tache(client, auth, texte="   ").status_code == 422
    assert tache(client, auth, texte="x" * 301).status_code == 422


def test_list_is_ordered_and_flags_overdue_tasks(client, auth):
    tache(client, auth, texte="Plus tard", echeance="2026-10-20")
    tache(client, auth, texte="Hier", echeance="2026-10-13")
    tache(client, auth, texte="Demain", echeance="2026-10-15")
    taches = liste(client, auth)
    assert [t["texte"] for t in taches] == ["Hier", "Demain", "Plus tard"]
    assert [t["en_retard"] for t in taches] == [True, False, False]
    assert [t["libelle"] for t in taches] == ["Mardi 13 octobre", "Demain", "Mardi 20 octobre"]


def test_checked_task_stays_visible_until_the_next_day(client, auth, maintenant):
    tid = tache(client, auth, echeance="2026-10-13").json()["id"]
    r = client.patch(f"/api/taches/{tid}", json={"faite": True}, headers=auth)
    assert r.status_code == 200 and r.json()["faite"] is True and r.json()["en_retard"] is False
    assert [t["faite"] for t in liste(client, auth)] == [True]  # barrée aujourd'hui (rattrapable)
    client.patch(f"/api/taches/{tid}", json={"faite": False}, headers=auth)
    assert [t["faite"] for t in liste(client, auth)] == [False]  # décochée
    client.patch(f"/api/taches/{tid}", json={"faite": True}, headers=auth)
    maintenant("2026-10-15T08:00")
    assert liste(client, auth) == []  # le lendemain, elle disparaît


def test_done_tasks_come_after_pending_ones(client, auth):
    faite = tache(client, auth, texte="Faite", echeance="2026-10-10").json()["id"]
    tache(client, auth, texte="À faire", echeance="2026-10-20")
    client.patch(f"/api/taches/{faite}", json={"faite": True}, headers=auth)
    assert [t["texte"] for t in liste(client, auth)] == ["À faire", "Faite"]


def test_day_follows_the_doctors_time_zone(client, auth, maintenant):
    maintenant("2026-10-15T00:30")  # 0 h 30 le 15 à Jérusalem = 23 h 30 le 14 à Paris
    tache(client, auth, echeance="2026-10-14")
    assert liste(client, auth)[0]["en_retard"] is True  # sans fuseau : heure d'Israël (13.5b)
    assert liste(client, auth, fuseau="Europe/Paris")[0]["en_retard"] is False
    assert client.get("/api/taches", params={"fuseau": "Mars/Olympus"}, headers=auth).status_code == 422


def test_delete_a_task(client, auth):
    tid = tache(client, auth).json()["id"]
    assert client.delete(f"/api/taches/{tid}", headers=auth).status_code == 204
    assert liste(client, auth) == []
    assert client.delete(f"/api/taches/{tid}", headers=auth).status_code == 404


def test_other_doctor_cannot_see_or_touch_tasks(client, auth, patient):
    tid = tache(client, auth, patient_id=patient["id"]).json()["id"]
    pirate = make_doctor(client, "pirate@example.com")
    assert liste(client, pirate) == []
    assert client.patch(f"/api/taches/{tid}", json={"faite": True}, headers=pirate).status_code == 404
    assert client.delete(f"/api/taches/{tid}", headers=pirate).status_code == 404
    assert tache(client, pirate, patient_id=patient["id"]).status_code == 404  # patient d'un autre médecin


def test_archived_patient_tasks_are_hidden(client, auth, patient, fake_llm):
    from tests.conftest import TEXTE

    tache(client, auth, patient_id=patient["id"])
    cid = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    client.post(f"/api/consultations/{cid}/validate", headers=auth)
    client.delete(f"/api/patients/{patient['id']}", headers=auth)  # consultation validée : archivé
    assert liste(client, auth) == []


def test_deleted_patient_tasks_are_deleted(client, auth, patient):
    tache(client, auth, patient_id=patient["id"])
    client.delete(f"/api/patients/{patient['id']}", headers=auth)  # sans consultation validée : supprimé
    from app.database import engine

    assert sqlite3.connect(engine.url.database).execute("select count(*) from taches").fetchone()[0] == 0


def test_tasks_are_traced_and_encrypted(client, auth):
    tid = tache(client, auth, texte="Rappeler Mme Leroy (douleur thoracique)").json()["id"]
    client.patch(f"/api/taches/{tid}", json={"faite": True}, headers=auth)
    client.delete(f"/api/taches/{tid}", headers=auth)
    journal = [(a["action"], a["entity"], a["entity_id"]) for a in client.get("/api/audit", headers=auth).json()]
    for action in ("tache_create", "tache_update", "tache_delete"):
        assert (action, "tache", tid) in journal
    tache(client, auth, texte="Rappeler Mme Leroy (douleur thoracique)")
    from app.database import engine

    texte = sqlite3.connect(engine.url.database).execute("select texte from taches").fetchone()[0]
    assert "Leroy" not in texte and "thoracique" not in texte


def test_patient_export_includes_tasks(client, auth, patient):
    tache(client, auth, texte="Rappeler pour les résultats", patient_id=patient["id"])
    exporte = client.get(f"/api/patients/{patient['id']}/export", headers=auth).json()
    assert [t["texte"] for t in exporte["taches"]] == ["Rappeler pour les résultats"]
