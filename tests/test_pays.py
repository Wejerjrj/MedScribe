"""Practice country. Step 12.8: Israel or France, chosen at sign-up. Step 13.5b: the product is only sold in Israel,
sign-up and "My account" no longer ask for a country — every account is Israeli (Israel time, 7-digit postcode, phone
read as Israeli). Step 13.5c: text messages only go to Israeli mobiles (+972) (owner's remark R9). Step 13.5d: the
`doctors.pays` column is removed, the old accounts in France were moved to Israel by the migration
(tests/test_migration_israel.py)."""

import re
from datetime import UTC, datetime, timedelta

import pytest

from app import rappels, sms
from app.database import SessionLocal
from app.i18n import t
from app.models import Doctor, Message, Patient
from tests.conftest import PROFIL
from tests.interface import source_js

SOURCE = source_js()
# Israeli practice: 7-digit postcode (מיקוד), Tel Aviv landline; with no language chosen (Hebrew).
PROFIL_IL = {**{k: v for k, v in PROFIL.items() if k != "langue"}, "code_postal": "6473925", "ville": "Tel Aviv",
             "telephone": "03-555-1234", "telephone_pays": "IL"}
MOT_DE_PASSE = "motdepasse-solide"


def inscrire(client, email="il@example.com", **corps):
    corps = {**corps, "email": email, "password": MOT_DE_PASSE}
    return client.post("/api/auth/register", json={k: v for k, v in corps.items() if v is not None})


def connecter(client, email="il@example.com"):
    r = client.post("/api/auth/login", data={"username": email, "password": MOT_DE_PASSE})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def medecin(email="il@example.com") -> Doctor:
    with SessionLocal() as db:
        return db.query(Doctor).filter_by(email=email).one()


# ---------- Sign-up: always an Israeli practice ----------

def test_registration_is_an_israeli_practice_in_hebrew(client):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    d = medecin()
    assert (d.fuseau, d.langue) == ("Asia/Jerusalem", "he")
    me = client.get("/api/auth/me", headers=connecter(client)).json()
    assert me["fuseau"] == "Asia/Jerusalem" and "pays" not in me  # no more practice country (13.5d)


def test_registration_screen_language_is_kept(client):
    """The doctor reads the sign-up screen in their language: that is the one kept (a French doctor living in Israel keeps
    French)."""
    assert inscrire(client, **PROFIL_IL, langue="fr").status_code == 201
    d = medecin()
    assert (d.fuseau, d.langue) == ("Asia/Jerusalem", "fr")


def test_a_country_sent_by_an_old_screen_is_ignored(client):
    """An old screen left open can still send "pays": the account is Israeli anyway."""
    assert inscrire(client, **PROFIL_IL, pays="FR").status_code == 201
    assert medecin().fuseau == "Asia/Jerusalem"


@pytest.mark.parametrize("code_postal, accepte", [
    ("6473925", True), ("75011", False), ("7501", False), ("64739255", False), ("647 3925", False),
])
def test_postal_code_has_seven_digits(client, code_postal, accepte):
    r = inscrire(client, **{**PROFIL_IL, "code_postal": code_postal})
    assert r.status_code == (201 if accepte else 422), r.text
    if not accepte:
        assert t("serveur.code_postal_invalide") in r.text


def test_practice_phone_without_country_is_read_in_israel(client):
    """"03-555-1234" with no country chosen: an Israeli number (and no longer a French one)."""
    assert inscrire(client, **{**PROFIL_IL, "telephone_pays": None}).status_code == 201
    assert medecin().telephone == "+97235551234"


def test_a_new_doctor_row_is_israeli():
    """Doctor created by code (evals, tools): Israel time; no more country column (13.5d)."""
    with SessionLocal() as db:
        d = Doctor(email="nouveau@example.com", password_hash="-", full_name="Nouveau Compte")
        db.add(d)
        db.commit()
        assert d.fuseau == "Asia/Jerusalem"
    assert not {"pays", "rpps", "numero_am"} & set(Doctor.__table__.columns.keys())


# ---------- « Mon compte » ----------

def test_profile_never_changes_the_country(client):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    r = client.put("/api/auth/profil", headers=connecter(client), json={**PROFIL_IL, "pays": "FR"})
    assert r.status_code == 200, r.text
    assert medecin().fuseau == "Asia/Jerusalem"


def test_profile_checks_the_seven_digit_postal_code(client):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    r = client.put("/api/auth/profil", headers=connecter(client), json={**PROFIL_IL, "code_postal": "75011"})
    assert r.status_code == 422 and t("serveur.code_postal_invalide") in r.text
    assert medecin().code_postal == "6473925"


def test_an_old_french_account_must_fix_its_postal_code_to_save_its_profile(client, auth):
    """Old Paris account moved to Israel by the migration (13.5d): its 5-digit postcode is kept as is, but to be fixed at
    the next profile change (plan of 13.2)."""
    with SessionLocal() as db:
        db.query(Doctor).one().code_postal = "75011"
        db.commit()
    profil = {**PROFIL_IL, "code_postal": "75011", "ville": "Paris"}
    assert client.put("/api/auth/profil", headers=auth, json=profil).status_code == 422
    assert client.get("/api/auth/me", headers=auth).json()["code_postal"] == "75011"
    assert client.put("/api/auth/profil", headers=auth, json=PROFIL_IL).status_code == 200


# ---------- Text messages only to Israeli mobiles (13.5c) ----------

def patient(client, auth, telephone, telephone_pays) -> int:
    r = client.post("/api/patients", headers=auth, json={"nom": "Levi", "prenom": "Noa", "telephone": telephone,
                                                          "telephone_pays": telephone_pays, "sms_accepte": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def envoyer(pid):
    with SessionLocal() as db:
        p = db.get(Patient, pid)
        sms.envoyer_sms(db, db.get(Doctor, p.doctor_id), p, "Bonjour, rappel de votre rendez-vous.", "rappel_rdv")
        db.commit()


@pytest.mark.parametrize("telephone, telephone_pays, part", [
    ("054-412-3456", "IL", True), ("06 12 34 56 78", "FR", False),
])
def test_sms_only_to_israeli_mobiles(client, telephone, telephone_pays, part):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    pid = patient(client, connecter(client), telephone, telephone_pays)
    if part:
        envoyer(pid)
    else:
        with pytest.raises(sms.EnvoiRefuse, match=re.escape(t("serveur.sms_hors_pays"))):
            envoyer(pid)
    with SessionLocal() as db:
        assert db.query(Message).count() == (1 if part else 0)


def test_results_preview_says_the_number_is_abroad(client, auth):
    pid = patient(client, auth, "06 12 34 56 78", "FR")
    r = client.post(f"/api/patients/{pid}/messages/resultats/apercu", headers=auth,
                    json={"examen": "prise de sang", "appreciation": "bons", "conseil": ""}).json()
    assert r["envoi_possible"] is False and r["raison"] == t("serveur.sms_hors_pays")
    assert "+972" in r["raison"] and "France" not in r["raison"]


def test_no_reminder_to_a_number_abroad(client, auth, monkeypatch):
    from app.routers import agenda

    maintenant = datetime(2026, 10, 15, 8, 0, tzinfo=UTC)
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: maintenant.astimezone(fuseau))
    pid = patient(client, auth, "06 12 34 56 78", "FR")
    r = client.post("/api/rdv", headers=auth, json={"debut": (maintenant + timedelta(hours=20)).isoformat(),
                                                    "duree_minutes": 20, "motif": "Contrôle", "patient_id": pid})
    assert r.status_code in (200, 201), r.text
    with SessionLocal() as db:
        assert rappels.envoyer_rappels(db, maintenant) == {"envoyes": 0, "par_courriel": 0, "ignores": 1}


# ---------- Interface ----------

def test_profile_form_asks_no_country_and_seven_digits():
    champs = SOURCE[SOURCE.index("function champsProfil"):SOURCE.index("function profilPanel")]
    assert "profil.pays" not in champs and "PAYS_CABINET" not in SOURCE and "pays: pays.value" not in champs
    assert 'tr("profil.code_postal_aide")' in champs and 'pattern: "[0-9]{7}"' in champs and "[0-9]{5}" not in champs


def test_phone_fields_propose_israel_first():
    """13.5c: Israel suggested for a new number and at the top of the list; no more practice country on the screen."""
    tel = SOURCE[SOURCE.index("function champTelephone"):SOURCE.index("function champsProfil")]
    assert 'pays.value = !infos ? "IL"' in tel
    assert "paysDuCabinet" not in SOURCE and "me.pays" not in SOURCE
    liste = SOURCE[SOURCE.index("const PAYS_TEL = ["):].split(chr(10))[1].lstrip()
    assert liste.startswith('["IL", 972], ["FR", 33]')


def test_number_without_country_is_israeli():
    from app import telephones

    assert telephones.PAYS_DEFAUT == "IL"
    assert telephones.normaliser("054-765-4321", None) == "+972547654321"
