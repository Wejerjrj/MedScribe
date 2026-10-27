"""Étape 18.7h : fermer son compte (règle 5.1.1(v) d'Apple, droit de la personne).

Le médecin ferme son compte depuis l'application (mot de passe, plus un code de double authentification s'il l'a activée) :
l'accès est coupé TOUT DE SUITE (connexion refusée, sessions fermées, page de rendez-vous éteinte, liens de PDF et espaces
de ses patients fermés, plus de rappels) mais RIEN N'EST EFFACÉ : délai de grâce de 30 jours, pendant lequel MedScribe rouvre le
compte à sa demande (`python -m app.fermeture --rouvrir`). L'effacement lui-même n'existe pas encore : il attend l'avis de l'avocat
sur la conservation du dossier médical (risque de perte de données)."""

from datetime import UTC, datetime, timedelta

import pyotp
from sqlalchemy import select

from app import fermeture, rappels
from app.config import get_settings
from app.database import SessionLocal
from app.models import AccesPatient, AuditLog, Doctor, LienDocument, PageRendezVous, Patient
from tests.conftest import PROFIL, make_doctor

MDP = "motdepasse-solide"


def fermer(client, auth, **corps):
    return client.post("/api/auth/fermeture", json={"password": MDP, **corps}, headers=auth)


def connexion(client, email="doc@example.com", mdp=MDP):
    return client.post("/api/auth/login", data={"username": email, "password": mdp})


def docteur(email="doc@example.com") -> Doctor:
    with SessionLocal() as db:
        d = db.scalars(select(Doctor).where(Doctor.email == email)).one()
        db.expunge(d)
        return d


def test_closing_needs_the_right_password(client, auth):
    r = fermer(client, auth, password="faux-mot-de-passe")
    assert r.status_code == 400 and r.json()["code"] == "serveur.mdp_ou_code"
    assert docteur().fermeture_demandee_le is None and connexion(client).status_code == 200
    with SessionLocal() as db:
        assert "fermeture_refusee" in [a.action for a in db.scalars(select(AuditLog))]


def test_closing_closes_the_door_at_once_and_says_until_when(client, auth):
    r = fermer(client, auth)
    assert r.status_code == 200
    jusque = datetime.fromisoformat(r.json()["efface_apres"])
    assert timedelta(days=29, hours=23) < jusque - datetime.now(UTC) <= timedelta(days=30)
    assert docteur().fermeture_demandee_le is not None
    refus = connexion(client)
    assert refus.status_code == 403 and refus.json()["code"] == "serveur.compte_ferme"
    assert jusque.date().isoformat() in refus.json()["detail"]
    assert client.get("/api/auth/me", headers=auth).status_code == 401  # la session en cours est fermée aussi


def test_a_wrong_password_on_a_closed_account_says_nothing_about_it(client, auth):
    fermer(client, auth)
    r = connexion(client, mdp="faux-mot-de-passe")
    assert r.status_code == 401 and r.json()["code"] != "serveur.compte_ferme"


def test_nothing_is_erased(client, auth, patient):
    fermer(client, auth)
    with SessionLocal() as db:
        assert db.scalars(select(Patient)).one().nom == "Dupont"
        assert db.scalars(select(Doctor)).one().email == "doc@example.com"


def test_the_two_factor_code_is_required_when_it_is_on(client, auth):
    secret = client.post("/api/auth/2fa/setup", headers=auth).json()["secret"]
    activation = client.post("/api/auth/2fa/enable", json={"code": pyotp.TOTP(secret).now()}, headers=auth)
    assert activation.status_code == 200
    auth2 = {"Authorization": f"Bearer {activation.json()['access_token']}"}
    sans = fermer(client, auth2)
    assert sans.status_code == 400 and docteur().fermeture_demandee_le is None
    faux = fermer(client, auth2, code="000000")
    assert faux.status_code == 400 and docteur().fermeture_demandee_le is None
    secours = activation.json()["recovery_codes"][0]
    assert fermer(client, auth2, code=secours).status_code == 200 and docteur().fermeture_demandee_le is not None


def test_closing_shuts_what_the_doctor_had_opened_to_the_outside(client, auth, patient, monkeypatch):
    monkeypatch.setattr(get_settings(), "espace_patient", True)
    with SessionLocal() as db:
        d = db.scalars(select(Doctor)).one()
        db.add(PageRendezVous(doctor_id=d.id, active=True, lien="abcdefghijklmnop", horaires={}))
        db.add(AccesPatient(doctor_id=d.id, patient_id=patient["id"], lien="0123456789abcdef"))
        db.commit()
    fermer(client, auth)
    with SessionLocal() as db:
        assert db.scalars(select(PageRendezVous)).one().active is False
        assert db.scalars(select(AccesPatient)).one().revoque_le is not None
        assert db.scalars(select(LienDocument)).all() == []  # aucun lien n'existait : rien à fermer, rien d'inventé
    assert client.get("/api/public/patient/0123456789abcdef").json()["etat"] == "revoque"


def test_document_links_are_revoked(client, auth, patient, fake_llm):
    from tests.test_lien_document import consultation

    cid = consultation(client, auth, patient["id"])
    with SessionLocal() as db:
        d = db.scalars(select(Doctor)).one()
        db.add(LienDocument(doctor_id=d.id, patient_id=patient["id"], consultation_id=cid, genre="cr",
                            jeton_empreinte="1" * 64, expire_le=datetime.now(UTC) + timedelta(days=5)))
        db.commit()
    fermer(client, auth)
    with SessionLocal() as db:
        assert db.scalars(select(LienDocument)).one().revoque_le is not None


def test_no_reminder_goes_out_for_a_closed_account(client, auth, monkeypatch):
    from app.routers import agenda

    maintenant = datetime(2026, 10, 15, 8, 0, tzinfo=UTC)
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: maintenant.astimezone(fuseau))
    p = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean", "telephone": "054-412-3456",
                                           "telephone_pays": "IL", "sms_accepte": True}, headers=auth).json()
    debut = maintenant + timedelta(hours=23, minutes=30)
    assert client.post("/api/rdv", json={"debut": debut.isoformat(), "patient_id": p["id"]}, headers=auth).status_code == 201
    fermer(client, auth)
    with SessionLocal() as db:
        assert rappels.envoyer_rappels(db, maintenant)["envoyes"] == 0


def test_another_doctor_is_untouched(client, auth):
    autre = make_doctor(client, "autre@example.com", {**PROFIL})
    fermer(client, auth)
    assert docteur("autre@example.com").fermeture_demandee_le is None
    assert client.get("/api/auth/me", headers=autre).status_code == 200
    assert connexion(client, "autre@example.com").status_code == 200


def test_the_closed_account_can_be_reopened_within_the_grace_period_and_listed_after_it(client, auth):
    fermer(client, auth)
    with SessionLocal() as db:
        assert fermeture.a_effacer(db) == []  # le délai de grâce n'est pas fini
        d = db.scalars(select(Doctor)).one()
        d.fermeture_demandee_le = datetime.now(UTC) - timedelta(days=31)
        db.commit()
        assert [x.email for x in fermeture.a_effacer(db)] == ["doc@example.com"]
        assert fermeture.rouvrir(db, "doc@example.com") is True
        db.commit()
    assert docteur().fermeture_demandee_le is None and connexion(client).status_code == 200
    with SessionLocal() as db:
        assert "compte_rouvert" in [a.action for a in db.scalars(select(AuditLog))]
        assert fermeture.rouvrir(db, "inconnu@example.com") is False


def test_nothing_in_the_code_erases_a_closed_account():
    """Tant que l'avocat n'a pas répondu (conservation du dossier médical), aucune tâche n'efface un compte fermé."""
    import inspect

    source = inspect.getsource(fermeture)
    assert "db.delete" not in source and ".delete(" not in source and "DELETE" not in source.upper().replace("DELETE_", "")


def test_the_grace_period_is_a_setting():
    assert get_settings().compte_grace_jours == 30
