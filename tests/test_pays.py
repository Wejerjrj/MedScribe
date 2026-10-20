"""Pays du cabinet. Étape 12.8 : Israël ou France, choisi à l'inscription. Étape 13.5b : le produit n'est vendu
qu'en Israël, l'inscription et « Mon compte » ne demandent plus de pays — tout nouveau compte est israélien (heure
d'Israël, code postal à 7 chiffres, téléphone lu en Israël). Les comptes d'avant 12.8 restés en France existent encore
dans la base jusqu'à la migration de 13.5d. Étape 13.5c : les SMS ne partent que vers les portables israéliens
(+972), pour tous les comptes (remarque R9 du propriétaire)."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app import rappels, sms
from app.database import SessionLocal
from app.i18n import t
from app.models import Doctor, Message, Patient
from tests.conftest import PROFIL, ancien_compte_francais

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")
# Cabinet israélien : code postal à 7 chiffres (מיקוד), fixe de Tel-Aviv ; sans langue choisie (l'hébreu).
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


# ---------- Inscription : toujours un cabinet israélien ----------

def test_registration_is_an_israeli_practice_in_hebrew(client):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    d = medecin()
    assert (d.pays, d.fuseau, d.langue) == ("IL", "Asia/Jerusalem", "he")
    me = client.get("/api/auth/me", headers=connecter(client)).json()
    assert (me["pays"], me["fuseau"]) == ("IL", "Asia/Jerusalem")


def test_registration_screen_language_is_kept(client):
    """Le médecin lit l'écran d'inscription dans sa langue : c'est elle qui reste (un médecin français installé en
    Israël garde le français)."""
    assert inscrire(client, **PROFIL_IL, langue="fr").status_code == 201
    d = medecin()
    assert (d.pays, d.fuseau, d.langue) == ("IL", "Asia/Jerusalem", "fr")


def test_a_country_sent_by_an_old_screen_is_ignored(client):
    """Un ancien écran resté ouvert peut encore envoyer « pays » : le compte est israélien quand même."""
    assert inscrire(client, **PROFIL_IL, pays="FR").status_code == 201
    assert (medecin().pays, medecin().fuseau) == ("IL", "Asia/Jerusalem")


@pytest.mark.parametrize("code_postal, accepte", [
    ("6473925", True), ("75011", False), ("7501", False), ("64739255", False), ("647 3925", False),
])
def test_postal_code_has_seven_digits(client, code_postal, accepte):
    r = inscrire(client, **{**PROFIL_IL, "code_postal": code_postal})
    assert r.status_code == (201 if accepte else 422), r.text
    if not accepte:
        assert t("serveur.code_postal_invalide") in r.text


def test_practice_phone_without_country_is_read_in_israel(client):
    """« 03-555-1234 » sans pays choisi : numéro d'Israël (et plus de la France)."""
    assert inscrire(client, **{**PROFIL_IL, "telephone_pays": None}).status_code == 201
    assert medecin().telephone == "+97235551234"


def test_a_new_doctor_row_is_israeli():
    """Médecin créé sans pays par le code (évals, outils) : Israël et son heure. Les comptes d'avant 12.8 gardent
    « FR » dans la base (valeur par défaut de la colonne) jusqu'à 13.5d."""
    with SessionLocal() as db:
        d = Doctor(email="nouveau@example.com", password_hash="-", full_name="Nouveau Compte")
        db.add(d)
        db.commit()
        assert (d.pays, d.fuseau) == ("IL", "Asia/Jerusalem")


# ---------- « Mon compte » ----------

def test_profile_never_changes_the_country(client):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    r = client.put("/api/auth/profil", headers=connecter(client), json={**PROFIL_IL, "pays": "FR"})
    assert r.status_code == 200, r.text
    assert (medecin().pays, medecin().fuseau) == ("IL", "Asia/Jerusalem")


def test_profile_checks_the_seven_digit_postal_code(client):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    r = client.put("/api/auth/profil", headers=connecter(client), json={**PROFIL_IL, "code_postal": "75011"})
    assert r.status_code == 422 and t("serveur.code_postal_invalide") in r.text
    assert medecin().code_postal == "6473925"


def test_an_old_french_account_must_fix_its_postal_code_to_save_its_profile(client, auth_fr):
    """Ancien compte de Paris (code postal à 5 chiffres) : gardé tel quel, mais à corriger à la prochaine
    modification du profil (plan de 13.2)."""
    profil = {**PROFIL_IL, "code_postal": "75011", "ville": "Paris"}
    assert client.put("/api/auth/profil", headers=auth_fr, json=profil).status_code == 422
    assert client.get("/api/auth/me", headers=auth_fr).json()["code_postal"] == "75011"
    assert client.put("/api/auth/profil", headers=auth_fr, json=PROFIL_IL).status_code == 200


# ---------- SMS seulement vers les numéros du pays du cabinet (ancien compte français : jusqu'à 13.5c) ----------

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


@pytest.mark.parametrize("francais, telephone, telephone_pays, part", [
    (False, "054-412-3456", "IL", True), (False, "06 12 34 56 78", "FR", False),
    # 13.5c : un ancien compte resté en France n'envoie plus vers la France, seulement vers Israël
    (True, "06 12 34 56 78", "FR", False), (True, "054-412-3456", "IL", True),
])
def test_sms_only_to_israeli_mobiles(client, francais, telephone, telephone_pays, part):
    assert inscrire(client, **PROFIL_IL).status_code == 201
    if francais:
        ancien_compte_francais("il@example.com")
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
        assert rappels.envoyer_rappels(db, maintenant) == {"envoyes": 0, "ignores": 1}


# ---------- Interface ----------

def test_profile_form_asks_no_country_and_seven_digits():
    champs = SOURCE[SOURCE.index("function champsProfil"):SOURCE.index("function profilPanel")]
    assert "profil.pays" not in champs and "PAYS_CABINET" not in SOURCE and "pays: pays.value" not in champs
    assert 'tr("profil.code_postal_aide")' in champs and 'pattern: "[0-9]{7}"' in champs and "[0-9]{5}" not in champs


def test_phone_fields_propose_israel_first():
    """13.5c : Israël proposé pour un nouveau numéro et en tête de la liste ; plus de pays du cabinet dans l'écran."""
    tel = SOURCE[SOURCE.index("function champTelephone"):SOURCE.index("function champsProfil")]
    assert 'pays.value = !infos ? "IL"' in tel
    assert "paysDuCabinet" not in SOURCE and "me.pays" not in SOURCE
    liste = SOURCE[SOURCE.index("const PAYS_TEL = ["):].split(chr(10))[1].lstrip()
    assert liste.startswith('["IL", 972], ["FR", 33]')


def test_number_without_country_is_israeli():
    from app import telephones

    assert telephones.PAYS_DEFAUT == "IL"
    assert telephones.normaliser("054-765-4321", None) == "+972547654321"
