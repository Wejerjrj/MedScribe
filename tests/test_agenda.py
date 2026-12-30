"""Step 9.1: the appointment engine (server).

The doctor enters their appointments themselves (patient of the practice, or person without a record: "new patient"). The
home screen shows the appointments left in the day, otherwise those of the next day that has some.
Times in Israel time (13.5b; Paris before); a time without a time zone sent by the browser is an Israel time.
"""

import sqlite3
from datetime import datetime

import pytest

from app.config import FUSEAU
from app.routers import agenda
from tests.conftest import make_doctor

# 14/10/2026 is a Wednesday: 19/10 Monday, 20/10 Tuesday.


def rdv(client, auth, debut, patient_id=None, nom_libre=None, duree=20, motif="Suivi tension"):
    corps = {"debut": debut, "duree_minutes": duree, "motif": motif}
    if patient_id is not None:
        corps["patient_id"] = patient_id
    if nom_libre is not None:
        corps["nom_libre"] = nom_libre
    return client.post("/api/rdv", json=corps, headers=auth)


def periode(client, auth, debut="2026-10-01", fin="2026-10-31"):
    return client.get("/api/rdv", params={"debut": debut, "fin": fin}, headers=auth)


@pytest.fixture
def maintenant(monkeypatch):
    """Freezes "now" (Israel time) for the next-appointments rule."""
    def regler(texte):
        instant = datetime.fromisoformat(texte).replace(tzinfo=FUSEAU)
        monkeypatch.setattr(agenda, "maintenant", lambda fuseau: instant.astimezone(fuseau))
    return regler


# ---------- Create, read, change, cancel ----------

def test_appointment_with_a_patient(client, auth, patient):
    r = rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"])
    assert r.status_code == 201, r.text
    cree = r.json()
    assert cree["patient_id"] == patient["id"] and cree["patient"] == "Jean DUPONT"
    assert cree["debut"].startswith("2026-10-20T09:00:00") and cree["debut"].endswith("+03:00")  # Israel time
    assert cree["fin"].startswith("2026-10-20T09:20:00") and cree["motif"] == "Suivi tension"
    assert [x["id"] for x in periode(client, auth).json()] == [cree["id"]]


def test_appointment_for_someone_without_a_record(client, auth):
    r = rdv(client, auth, "2026-10-20T10:00", nom_libre="  M. Leroy (nouveau patient)  ")
    assert r.status_code == 201 and r.json()["patient"] == "M. Leroy (nouveau patient)" and r.json()["patient_id"] is None


@pytest.mark.parametrize("cible", [{}, {"patient_id": 1, "nom_libre": "M. Leroy"}], ids=["personne", "les_deux"])
def test_exactly_one_person_is_required(client, auth, patient, cible):
    assert rdv(client, auth, "2026-10-20T10:00", **cible).status_code == 422


@pytest.mark.parametrize("duree", [0, 4, 481])
def test_duration_is_checked(client, auth, patient, duree):
    assert rdv(client, auth, "2026-10-20T10:00", patient_id=patient["id"], duree=duree).status_code == 422


def test_explicit_timezone_is_respected(client, auth, patient):
    r = rdv(client, auth, "2026-10-20T07:00:00Z", patient_id=patient["id"])  # 7 h UTC = 10 h en Israël
    assert r.json()["debut"].startswith("2026-10-20T10:00:00+03:00")


def test_winter_time_is_handled(client, auth, patient):
    r = rdv(client, auth, "2026-11-10T09:00", patient_id=patient["id"])  # winter time in Israel: UTC+2
    assert r.json()["debut"] == "2026-11-10T09:00:00+02:00"


def test_appointment_can_be_moved_and_cancelled(client, auth, patient):
    cid = rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"]).json()["id"]
    r = client.put(f"/api/rdv/{cid}", json={"debut": "2026-10-21T15:30", "duree_minutes": 30, "patient_id": patient["id"],
                                             "motif": None}, headers=auth)
    assert r.status_code == 200 and r.json()["debut"].startswith("2026-10-21T15:30") and r.json()["motif"] is None
    assert client.delete(f"/api/rdv/{cid}", headers=auth).status_code == 204
    assert periode(client, auth).json() == []
    assert client.delete(f"/api/rdv/{cid}", headers=auth).status_code == 404


def test_period_is_bounded(client, auth):
    assert periode(client, auth, "2026-10-01", "2026-12-31").status_code == 422  # more than 62 days
    assert periode(client, auth, "2026-10-31", "2026-10-01").status_code == 422
    assert periode(client, auth, "2026-10-01", "2026-10-01").status_code == 200


def test_period_is_in_paris_days(client, auth, patient):
    """An appointment at 0:30 on the 21st (Paris time) belongs to the 21st, not the 20th (even if it is 22:30 UTC on the
    20th)."""
    rdv(client, auth, "2026-10-21T00:30", patient_id=patient["id"])
    assert periode(client, auth, "2026-10-20", "2026-10-20").json() == []
    assert len(periode(client, auth, "2026-10-21", "2026-10-21").json()) == 1


# ---------- Chevauchements ----------

def test_overlapping_appointments_are_refused(client, auth, patient):
    rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"], duree=30)
    r = rdv(client, auth, "2026-10-20T09:15", nom_libre="M. Leroy")
    assert r.status_code == 409 and "09:00" in r.json()["detail"]
    assert rdv(client, auth, "2026-10-20T08:45", nom_libre="M. Leroy", duree=30).status_code == 409


def test_back_to_back_appointments_are_allowed(client, auth, patient):
    rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"], duree=30)
    assert rdv(client, auth, "2026-10-20T09:30", nom_libre="M. Leroy").status_code == 201
    assert rdv(client, auth, "2026-10-20T08:40", nom_libre="Mme Petit").status_code == 201


def test_moving_an_appointment_does_not_collide_with_itself(client, auth, patient):
    cid = rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"], duree=30).json()["id"]
    r = client.put(f"/api/rdv/{cid}", json={"debut": "2026-10-20T09:10", "duree_minutes": 30,
                                             "patient_id": patient["id"]}, headers=auth)
    assert r.status_code == 200


def test_other_doctors_schedule_does_not_collide(client, auth, patient):
    rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"])
    autre = make_doctor(client, "autre@example.com")
    assert rdv(client, autre, "2026-10-20T09:00", nom_libre="M. Leroy").status_code == 201


# ---------- Isolation, journal, chiffrement ----------

def test_appointments_are_private_to_each_doctor(client, auth, patient):
    cid = rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"]).json()["id"]
    autre = make_doctor(client, "autre@example.com")
    assert periode(client, autre).json() == []
    assert client.delete(f"/api/rdv/{cid}", headers=autre).status_code == 404
    assert client.put(f"/api/rdv/{cid}", json={"debut": "2026-10-20T10:00", "nom_libre": "X"},
                      headers=autre).status_code == 404
    assert rdv(client, autre, "2026-10-22T09:00", patient_id=patient["id"]).status_code == 404  # another doctor's patient


def test_appointments_are_traced_and_encrypted(client, auth, patient):
    cid = rdv(client, auth, "2026-10-20T09:00", nom_libre="M. Leroy", motif="Douleur thoracique").json()["id"]
    client.delete(f"/api/rdv/{cid}", headers=auth)
    journal = [(a["action"], a["entity"], a["entity_id"]) for a in client.get("/api/audit", headers=auth).json()]
    assert ("rdv_create", "rendez_vous", cid) in journal and ("rdv_delete", "rendez_vous", cid) in journal
    rdv(client, auth, "2026-10-20T09:00", nom_libre="M. Leroy", motif="Douleur thoracique")
    from app.database import engine

    nom, motif = sqlite3.connect(engine.url.database).execute("select nom_libre, motif from rendez_vous").fetchone()
    assert "Leroy" not in nom and "thoracique" not in motif


def test_archived_patient_appointments_are_hidden(client, auth, patient, fake_llm):
    from tests.conftest import TEXTE

    rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"])
    cid = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    client.post(f"/api/consultations/{cid}/validate", headers=auth)
    client.delete(f"/api/patients/{patient['id']}", headers=auth)  # validated consultation: archived
    assert periode(client, auth).json() == []


def test_deleted_patient_appointments_are_deleted(client, auth, patient):
    rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"])
    client.delete(f"/api/patients/{patient['id']}", headers=auth)  # without a validated consultation: removed
    assert periode(client, auth).json() == []
    from app.database import engine

    assert sqlite3.connect(engine.url.database).execute("select count(*) from rendez_vous").fetchone()[0] == 0


# ---------- « Prochains rendez-vous » (accueil) ----------

def test_next_appointments_at_noon_are_the_rest_of_today(client, auth, patient, maintenant):
    for debut in ("2026-10-20T09:00", "2026-10-20T11:50", "2026-10-20T14:00", "2026-10-21T10:00"):
        rdv(client, auth, debut, nom_libre=f"Patient {debut[-5:]}")
    maintenant("2026-10-20T12:00")
    r = client.get("/api/rdv/prochains", headers=auth).json()
    assert r["libelle"] == "Aujourd'hui" and r["jour"] == "2026-10-20"
    assert [x["debut"][11:16] for x in r["rendez_vous"]] == ["11:50", "14:00"]  # 11 h 50 : encore en cours


def test_in_the_evening_it_shows_tomorrow(client, auth, maintenant):
    rdv(client, auth, "2026-10-20T09:00", nom_libre="Ce matin")
    rdv(client, auth, "2026-10-21T08:30", nom_libre="Demain matin")
    rdv(client, auth, "2026-10-21T17:00", nom_libre="Demain soir")
    rdv(client, auth, "2026-10-22T09:00", nom_libre="Après-demain")
    maintenant("2026-10-20T19:00")
    r = client.get("/api/rdv/prochains", headers=auth).json()
    assert r["libelle"] == "Demain" and [x["patient"] for x in r["rendez_vous"]] == ["Demain matin", "Demain soir"]


def test_next_working_day_is_named(client, auth, maintenant):
    rdv(client, auth, "2026-10-19T09:00", nom_libre="Lundi")  # nothing on Saturday or Sunday
    maintenant("2026-10-16T18:30")  # vendredi soir
    r = client.get("/api/rdv/prochains", headers=auth).json()
    assert r["libelle"] == "Lundi 19 octobre" and r["jour"] == "2026-10-19"


def test_just_before_midnight(client, auth, maintenant):
    rdv(client, auth, "2026-10-21T00:10", nom_libre="Garde de nuit")
    maintenant("2026-10-20T23:50")
    assert client.get("/api/rdv/prochains", headers=auth).json()["libelle"] == "Demain"


def test_no_upcoming_appointment(client, auth, maintenant):
    rdv(client, auth, "2026-10-20T09:00", nom_libre="Passé")
    maintenant("2026-10-20T12:00")
    r = client.get("/api/rdv/prochains", headers=auth).json()
    assert r == {"jour": None, "libelle": None, "rendez_vous": []}


def test_patient_export_includes_appointments(client, auth, patient):
    rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"], motif="Résultats prise de sang")
    exporte = client.get(f"/api/patients/{patient['id']}/export", headers=auth).json()
    assert [r["motif"] for r in exporte["rendez_vous"]] == ["Résultats prise de sang"]



# ---------- The doctor's time zone (their browser) ----------
# The development PC is on Israel time: the calendar must follow the time zone of the doctor's device, otherwise "in
# progress" / "in 25 min" / "tomorrow" would be an hour off. Without it: Israel time (13.5b).

def test_times_are_shown_in_the_doctors_time_zone(client, auth, patient):
    rdv(client, auth, "2026-10-20T07:00:00Z", patient_id=patient["id"])  # 9:00 in Paris, 10:00 in Jerusalem
    r = client.get("/api/rdv", params={"debut": "2026-10-20", "fin": "2026-10-20", "fuseau": "Asia/Jerusalem"},
                   headers=auth).json()
    assert r[0]["debut"] == "2026-10-20T10:00:00+03:00"


def test_days_follow_the_doctors_time_zone(client, auth, patient):
    rdv(client, auth, "2026-10-20T21:30:00Z", patient_id=patient["id"])  # 21 October at 0:30 in Jerusalem
    jour = {"debut": "2026-10-21", "fin": "2026-10-21"}
    assert len(client.get("/api/rdv", params=jour, headers=auth).json()) == 1  # without a time zone: Israel time
    # in Paris, it is still the 20th (23:30)
    assert client.get("/api/rdv", params={**jour, "fuseau": "Europe/Paris"}, headers=auth).json() == []


def test_next_appointments_in_the_doctors_time_zone(client, auth, maintenant):
    rdv(client, auth, "2026-10-20T21:30:00Z", nom_libre="Tard")  # 23:30 in Paris, 0:30 on the 21st in Jerusalem
    maintenant("2026-10-21T00:00")  # midnight in Jerusalem = 23:00 in Paris: it is still the 20th there
    paris = client.get("/api/rdv/prochains", params={"fuseau": "Europe/Paris"}, headers=auth).json()
    jerusalem = client.get("/api/rdv/prochains", headers=auth).json()  # without a time zone: Israel time
    assert paris["libelle"] == "Aujourd'hui" and paris["jour"] == "2026-10-20"
    assert jerusalem["libelle"] == "Aujourd'hui" and jerusalem["jour"] == "2026-10-21"
    assert jerusalem["rendez_vous"][0]["debut"] == "2026-10-21T00:30:00+03:00"


def test_overlap_message_uses_the_doctors_time_zone(client, auth, patient):
    rdv(client, auth, "2026-10-20T07:00:00Z", patient_id=patient["id"])
    r = client.post("/api/rdv", params={"fuseau": "Asia/Jerusalem"}, headers=auth,
                    json={"debut": "2026-10-20T07:10:00Z", "nom_libre": "M. Leroy"})
    assert r.status_code == 409 and "10:00" in r.json()["detail"]


@pytest.mark.parametrize("fuseau", ["Mars/Olympus", "../etc/passwd", ""])
def test_unknown_time_zone_is_refused(client, auth, fuseau):
    r = client.get("/api/rdv/prochains", params={"fuseau": fuseau}, headers=auth)
    assert r.status_code == 422


# ---------- Step 9.4: appointment ↔ record ----------

def a_venir(client, auth, patient_id, **params):
    return client.get(f"/api/rdv/patient/{patient_id}", params=params, headers=auth)


def test_patient_upcoming_appointments(client, auth, patient, maintenant):
    autre = client.post("/api/patients", json={"nom": "Martin", "prenom": "Paul"}, headers=auth).json()
    rdv(client, auth, "2026-10-20T09:00", patient_id=patient["id"], motif="Passé")
    rdv(client, auth, "2026-10-20T11:50", patient_id=patient["id"], motif="En cours")
    rdv(client, auth, "2026-10-27T10:00", patient_id=patient["id"], motif="Dans une semaine")
    rdv(client, auth, "2026-10-21T10:00", patient_id=autre["id"], motif="Un autre patient")
    maintenant("2026-10-20T12:00")
    r = a_venir(client, auth, patient["id"])
    assert r.status_code == 200 and [x["motif"] for x in r.json()] == ["En cours", "Dans une semaine"]


def test_patient_upcoming_appointments_in_the_doctors_time_zone(client, auth, patient):
    rdv(client, auth, "2099-10-20T07:00:00Z", patient_id=patient["id"])
    assert a_venir(client, auth, patient["id"], fuseau="Asia/Jerusalem").json()[0]["debut"] == "2099-10-20T10:00:00+03:00"


def test_patient_upcoming_appointments_are_private(client, auth, patient):
    rdv(client, auth, "2099-10-20T09:00", patient_id=patient["id"])
    autre = make_doctor(client, "autre@example.com")
    assert a_venir(client, autre, patient["id"]).status_code == 404
    assert a_venir(client, auth, 9999).status_code == 404


def test_new_patient_appointment_can_be_attached_to_their_record(client, auth, patient, maintenant):
    """"Mr Leroy (new patient)": once his record is created, the appointment is attached to it."""
    cree = rdv(client, auth, "2026-10-20T09:00", nom_libre="M. Leroy (nouveau patient)", motif="Première consultation").json()
    leroy = client.post("/api/patients", json={"nom": "Leroy", "prenom": "Marc"}, headers=auth).json()
    r = client.put(f"/api/rdv/{cree['id']}", headers=auth, json={"debut": cree["debut"], "duree_minutes": 20,
                                                                    "patient_id": leroy["id"], "motif": cree["motif"]})
    assert r.status_code == 200 and r.json()["patient"] == "Marc LEROY" and r.json()["debut"] == cree["debut"]
    maintenant("2026-10-20T08:00")
    assert [x["id"] for x in a_venir(client, auth, leroy["id"]).json()] == [cree["id"]]  # visible depuis son dossier
    from app.database import engine

    assert sqlite3.connect(engine.url.database).execute("select nom_libre from rendez_vous").fetchone()[0] is None
