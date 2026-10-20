"""Étape 12.8 : pays du cabinet, Israël (marché principal, proposé par défaut) ou France, choisi à l'inscription et
modifiable dans « Mon compte ». Il fixe le fuseau du cabinet (heure des rappels), la langue d'un compte créé sans
langue, le pays proposé pour les téléphones, le format du code postal, et les SMS ne partent que vers les numéros
de ce pays (remarque R9 du propriétaire)."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app import pays, rappels, sms
from app.database import SessionLocal
from app.i18n import t
from app.models import Doctor, Message, Patient
from tests.conftest import PROFIL, PROFIL_FR

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")
# Cabinet israélien : code postal à 7 chiffres (מיקוד), fixe de Tel-Aviv ; sans langue choisie (celle du pays).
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


# ---------- Inscription ----------

def test_israel_is_the_default_country_with_its_time_zone_and_hebrew():
    """Compte créé sans pays ni langue (par l'API) : Israël, heure d'Israël, hébreu."""
    assert pays.PAYS_DEFAUT == "IL"
    assert set(pays.PAYS) == {"IL", "FR"}


def test_registration_without_country_is_an_israeli_practice(client):
    assert inscrire(client, **{**PROFIL_IL, "pays": None}).status_code == 201
    d = medecin()
    assert (d.pays, d.fuseau, d.langue) == ("IL", "Asia/Jerusalem", "he")


def test_registration_screen_language_is_kept(client):
    """Le médecin lit l'écran d'inscription dans sa langue : c'est elle qui reste (un médecin français installé en
    Israël garde le français)."""
    assert inscrire(client, **PROFIL_IL, langue="fr").status_code == 201
    d = medecin()
    assert (d.pays, d.fuseau, d.langue) == ("IL", "Asia/Jerusalem", "fr")


def test_french_practice(client):
    assert inscrire(client, "fr@example.com", **PROFIL_FR).status_code == 201
    d = medecin("fr@example.com")
    assert (d.pays, d.fuseau, d.langue) == ("FR", "Europe/Paris", "fr")
    assert client.get("/api/auth/me", headers=connecter(client, "fr@example.com")).json()["pays"] == "FR"


def test_unknown_country_is_refused(client):
    assert inscrire(client, **{**PROFIL_FR, "pays": "BE"}).status_code == 422


@pytest.mark.parametrize("code_pays, code_postal, accepte", [
    ("IL", "6473925", True), ("IL", "75011", False), ("FR", "75011", True), ("FR", "6473925", False),
    ("FR", "7501", False),
])
def test_postal_code_follows_the_country(client, code_pays, code_postal, accepte):
    base = PROFIL_IL if code_pays == "IL" else PROFIL_FR
    r = inscrire(client, **{**base, "code_postal": code_postal})
    assert r.status_code == (201 if accepte else 422), r.text
    if not accepte:
        assert t("serveur.code_postal_invalide") in r.text


def test_practice_phone_without_country_is_read_in_the_practice_country(client):
    """« 03-555-1234 » sans pays choisi : numéro d'Israël pour un cabinet israélien (et plus de la France)."""
    assert inscrire(client, **{**PROFIL_IL, "telephone_pays": None}).status_code == 201
    assert medecin().telephone == "+97235551234"


def test_accounts_created_before_keep_france(client):
    """Les comptes d'avant 12.8 restent en France (jusqu'à 13.5d, qui les passe en Israël)."""
    with SessionLocal() as db:
        d = Doctor(email="ancien@example.com", password_hash="-", full_name="Ancien Compte")
        db.add(d)
        db.commit()
        assert (d.pays, d.fuseau) == ("FR", "Europe/Paris")


# ---------- « Mon compte » ----------

def test_changing_country_changes_the_time_zone(client):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    auth = connecter(client)
    r = client.put("/api/auth/profil", headers=auth, json=PROFIL_FR)
    assert r.status_code == 200, r.text
    assert (r.json()["pays"], r.json()["fuseau"]) == ("FR", "Europe/Paris")
    assert (medecin().pays, medecin().fuseau) == ("FR", "Europe/Paris")


def test_profile_without_country_keeps_it_and_checks_its_postal_code(client):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    auth = connecter(client)
    sans_pays = {k: v for k, v in PROFIL_IL.items() if k != "pays"}
    assert client.put("/api/auth/profil", headers=auth, json=sans_pays).status_code == 200
    assert medecin().pays == "IL"
    r = client.put("/api/auth/profil", headers=auth, json={**sans_pays, "code_postal": "75011"})
    assert r.status_code == 422 and r.json()["code"] == "serveur.code_postal_invalide"
    assert medecin().code_postal == "6473925"


# ---------- SMS seulement vers les numéros du pays du cabinet ----------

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


@pytest.mark.parametrize("profil, telephone, telephone_pays, part", [
    (PROFIL_IL, "054-412-3456", "IL", True), (PROFIL_IL, "06 12 34 56 78", "FR", False),
    (PROFIL_FR, "06 12 34 56 78", "FR", True), (PROFIL_FR, "054-412-3456", "IL", False),
])
def test_sms_only_to_numbers_of_the_practice_country(client, profil, telephone, telephone_pays, part):
    assert inscrire(client, **profil).status_code == 201
    pid = patient(client, connecter(client), telephone, telephone_pays)
    if part:
        envoyer(pid)
    else:
        with pytest.raises(sms.EnvoiRefuse, match=re.escape(t("serveur.sms_hors_pays"))):
            envoyer(pid)
    with SessionLocal() as db:
        assert db.query(Message).count() == (1 if part else 0)


def test_results_preview_says_the_number_is_abroad(client):
    assert inscrire(client, **PROFIL_FR).status_code == 201
    auth = connecter(client)
    pid = patient(client, auth, "054-412-3456", "IL")
    r = client.post(f"/api/patients/{pid}/messages/resultats/apercu", headers=auth,
                    json={"examen": "prise de sang", "appreciation": "bons", "conseil": ""}).json()
    assert r["envoi_possible"] is False and r["raison"] == t("serveur.sms_hors_pays")


def test_no_reminder_to_a_number_abroad(client, monkeypatch):
    from app.routers import agenda

    maintenant = datetime(2026, 10, 15, 8, 0, tzinfo=UTC)
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: maintenant.astimezone(fuseau))
    assert inscrire(client, **PROFIL_FR).status_code == 201
    auth = connecter(client)
    pid = patient(client, auth, "054-412-3456", "IL")
    r = client.post("/api/rdv", headers=auth, json={"debut": (maintenant + timedelta(hours=20)).isoformat(),
                                                    "duree_minutes": 20, "motif": "Contrôle", "patient_id": pid})
    assert r.status_code in (200, 201), r.text
    with SessionLocal() as db:
        assert rappels.envoyer_rappels(db, maintenant) == {"envoyes": 0, "ignores": 1}


# ---------- Interface ----------

def test_profile_form_offers_the_two_countries_israel_first():
    champs = SOURCE[SOURCE.index("function champsProfil"):SOURCE.index("function profilPanel")]
    assert 'tr("profil.pays")' in champs and 'tr("profil.pays_aide")' in champs
    assert "PAYS_CABINET" in champs and "pays: inputs.pays" not in champs  # le pays n'est pas un simple texte
    assert 'const PAYS_CABINET = ["IL", "FR"]' in SOURCE
    # code postal : 7 chiffres en Israël, 5 en France
    assert 'tr("profil.code_postal_aide_il")' in champs and "[0-9]{7}" in champs


def test_phone_fields_propose_the_practice_country():
    tel = SOURCE[SOURCE.index("function champTelephone"):SOURCE.index("function champsProfil")]
    assert "paysDuCabinet()" in tel and 'pays.value = !infos ? "FR"' not in tel
    assert 'function paysDuCabinet() { return (me && me.pays) || "IL"; }' in SOURCE
