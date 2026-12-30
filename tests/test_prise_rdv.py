"""Step 16.7a: settings of the online appointment booking page (owner's request, "at any cost").

Each doctor has THEIR page, off by default, at a random address (`/rdv/<lien>`: never their name, and a leaked link can be
replaced); opening hours per weekday (default: Israeli week, Sunday to Thursday, 8 am–1 pm and 4 pm–7 pm), slot length,
how many days ahead, minimum notice before an appointment, short message shown to patients. Everything is checked by the
server; each change is logged."""

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import AuditLog
from tests.conftest import make_doctor

URL = "/api/prise-rdv"
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def lire(client, auth) -> dict:
    r = client.get(URL, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def reglages(**kw) -> dict:
    d = {"active": True, "duree_minutes": 20, "horizon_jours": 21, "delai_heures": 2, "message": "",
         "horaires": {j: [] for j in JOURS}}
    d["horaires"].update({"dimanche": [["08:00", "13:00"]], "lundi": [["08:00", "12:00"], ["15:00", "18:30"]]})
    d.update(kw)
    return d


def test_needs_a_login(client):
    assert client.get(URL).status_code == 401


def test_default_page_is_off_with_a_random_link_and_israeli_week(client, auth):
    r = lire(client, auth)
    assert r["active"] is False and r["duree_minutes"] == 20 and r["horizon_jours"] == 21 and r["delai_heures"] == 2
    assert len(r["lien"]) >= 16 and r["url"] == f"http://localhost:8000/rdv/{r['lien']}"
    assert "test" not in r["lien"].lower() and "docteur" not in r["lien"].lower()  # never the doctor's name
    ouverts = {j for j, plages in r["horaires"].items() if plages}
    assert ouverts == {"dimanche", "lundi", "mardi", "mercredi", "jeudi"}
    assert r["horaires"]["dimanche"] == [["08:00", "13:00"], ["16:00", "19:00"]]
    assert lire(client, auth)["lien"] == r["lien"]  # created once


def test_each_doctor_has_his_own_page(client, auth):
    autre = make_doctor(client, "autre@example.com")
    assert lire(client, auth)["lien"] != lire(client, autre)["lien"]


def test_settings_are_saved_and_logged(client, auth):
    r = client.put(URL, json=reglages(message="Pour une urgence, appelez le cabinet."), headers=auth)
    assert r.status_code == 200, r.text
    r = lire(client, auth)
    assert r["active"] is True and r["horaires"]["lundi"] == [["08:00", "12:00"], ["15:00", "18:30"]]
    assert r["horaires"]["mardi"] == [] and r["message"] == "Pour une urgence, appelez le cabinet."
    with SessionLocal() as db:
        assert db.scalars(select(AuditLog).where(AuditLog.action == "prise_rdv_reglages")).first() is not None


@pytest.mark.parametrize("modif", [
    {"duree_minutes": 7}, {"duree_minutes": 500}, {"horizon_jours": 0}, {"horizon_jours": 200},
    {"delai_heures": -1}, {"delai_heures": 100}, {"message": "x" * 301},
])
def test_invalid_numbers_are_refused(client, auth, modif):
    assert client.put(URL, json=reglages(**modif), headers=auth).status_code == 422


@pytest.mark.parametrize("plages", [
    [["13:00", "08:00"]],  # end before the start
    [["08:00", "08:00"]],  # vide
    [["08:00", "12:00"], ["11:00", "14:00"]],  # chevauchement
    [["8h", "12h"]],  # format
    [["08:00", "24:30"]],
    [["08:00", "09:00"], ["10:00", "11:00"], ["12:00", "13:00"], ["14:00", "15:00"], ["16:00", "17:00"]],  # > 4 plages
    [["08:00"]],
])
def test_invalid_opening_hours_are_refused(client, auth, plages):
    corps = reglages()
    corps["horaires"]["mardi"] = plages
    assert client.put(URL, json=corps, headers=auth).status_code == 422


def test_unknown_day_is_refused(client, auth):
    corps = reglages()
    corps["horaires"]["jour8"] = [["08:00", "09:00"]]
    assert client.put(URL, json=corps, headers=auth).status_code == 422


def test_ranges_are_sorted(client, auth):
    corps = reglages()
    corps["horaires"]["mardi"] = [["15:00", "18:00"], ["08:00", "12:00"]]
    client.put(URL, json=corps, headers=auth)
    assert lire(client, auth)["horaires"]["mardi"] == [["08:00", "12:00"], ["15:00", "18:00"]]


def test_a_new_link_kills_the_old_one(client, auth):
    avant = lire(client, auth)["lien"]
    r = client.post(URL + "/nouveau-lien", headers=auth)
    assert r.status_code == 200 and r.json()["lien"] != avant
    assert lire(client, auth)["lien"] == r.json()["lien"]
    with SessionLocal() as db:
        assert db.scalars(select(AuditLog).where(AuditLog.action == "prise_rdv_nouveau_lien")).first() is not None
