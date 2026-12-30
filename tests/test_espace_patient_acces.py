"""Step 17.9a: the patient's access to their space (app/espace_patient.py, routers/espace_patient.py).

The doctor invites (text message or e-mail, consent already ticked); the patient opens their `/patient/<lien>` address
(random link, one per doctor, which opens nothing on its own), receives a code by text message or e-mail and logs in with
THEIR ת״ז + this code. Short session, separate from the doctor's (another key, another kind of token), revoked by the
doctor. Off by default."""

import re
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select

from app import espace_patient
from app.config import get_settings
from app.database import SessionLocal
from app.models import AccesPatient, AuditLog
from tests.conftest import make_doctor
from tests.espace import (
    MAILS_PARTIS,
    SMS_PARTIS,
    TZ,
    code_envoye,
    connexion,
    creer_patient,
    demander_code,
    entete,
    etat,
    inviter,
    lien_envoye,
)
from tests.test_courriels import choisir

pytestmark = pytest.mark.usefixtures("facteurs")  # space on, text messages and e-mails captured (tests/espace.py)


def acces() -> AccesPatient:
    with SessionLocal() as db:
        return db.scalars(select(AccesPatient)).one()


def actions() -> list[str]:
    with SessionLocal() as db:
        return [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity == "acces_patient").order_by(AuditLog.id))]


# ---------- Off by default ----------

def test_the_patient_space_is_off_by_default(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "espace_patient", False)
    p = creer_patient(client, auth)
    assert client.get(f"/api/patients/{p['id']}/espace", headers=auth).json()["actif"] is False
    r = inviter(client, auth, p["id"])
    assert r.status_code == 409 and r.json()["code"] == "serveur.espace_eteint"
    assert etat(client, "a" * 16).status_code == 404 and client.get("/patient/" + "a" * 16).status_code == 404
    assert SMS_PARTIS == [] and MAILS_PARTIS == []


def test_the_demo_turns_it_on(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "espace_patient", False)
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    p = creer_patient(client, auth)
    assert inviter(client, auth, p["id"]).status_code == 201


# ---------- Invitation by the doctor ----------

def test_invitation_by_sms_carries_a_link_and_nothing_medical(client, auth):
    p = creer_patient(client, auth)
    r = inviter(client, auth, p["id"])
    assert r.status_code == 201, r.text
    assert r.json()["statut"] == "invite" and r.json()["lien"].endswith(lien_envoye())
    numero, texte = SMS_PARTIS[-1]
    assert numero == "+972507654321" and "http://localhost:8000/patient/" in texte and "Test Docteur" in texte
    assert not any(m in texte.lower() for m in ("diagnostic", "ordonnance", "résultat", "allergie"))
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "espace_invitation").count() == 1


def test_invitation_by_email_goes_through_the_doctor_mailbox(client, auth):
    assert choisir(client, auth, "dr.cohen").status_code == 200
    p = creer_patient(client, auth)
    r = inviter(client, auth, p["id"], "email")
    assert r.status_code == 201, r.text
    assert "/patient/" in MAILS_PARTIS[-1] and SMS_PARTIS == []
    assert r.json()["statut"] == "invite"


def test_what_the_doctor_screen_says_before_inviting(client, auth):
    p = creer_patient(client, auth, sms_accepte=False, email=None, email_accepte=False)
    e = client.get(f"/api/patients/{p['id']}/espace", headers=auth).json()
    assert e["actif"] is True and e["statut"] is None and e["lien"] is None
    assert e["canaux"]["sms"] == "serveur.sms_sans_accord" and e["canaux"]["email"] is not None
    r = inviter(client, auth, p["id"])
    assert r.status_code == 409 and r.json()["code"] == "serveur.espace_sans_canal"


def test_a_patient_without_identity_number_cannot_be_invited(client, auth):
    p = creer_patient(client, auth, numero_identite=None)
    r = inviter(client, auth, p["id"])
    assert r.status_code == 409 and r.json()["code"] == "serveur.espace_sans_identite" and SMS_PARTIS == []


def test_an_archived_patient_cannot_be_invited_and_closes_the_access(client, auth, invite):
    pid, lien = invite
    assert demander_code(client, lien).status_code == 200
    code = code_envoye()
    with SessionLocal() as db:
        from app.models import Patient
        db.get(Patient, pid).archived_at = datetime.now(UTC)
        db.commit()
    assert connexion(client, lien, code).status_code == 410
    assert inviter(client, auth, pid).status_code == 404


def test_reinviting_keeps_the_same_link_and_one_access_row(client, auth, invite):
    pid, lien = invite
    r = inviter(client, auth, pid)
    assert r.status_code == 201 and lien_envoye() == lien and len(SMS_PARTIS) == 2
    assert acces().lien == lien


def test_another_doctor_cannot_touch_the_patient(client, auth, invite):
    pid, _ = invite
    autre = make_doctor(client, "autre@example.com")
    assert client.get(f"/api/patients/{pid}/espace", headers=autre).status_code == 404
    assert inviter(client, autre, pid).status_code == 404
    assert client.post(f"/api/patients/{pid}/espace/revoquer", headers=autre).status_code == 404
    assert client.post(f"/api/patients/{pid}/espace/nouveau-lien", headers=autre).status_code == 404


# ---------- Page publique du lien ----------

def test_the_public_state_shows_the_doctor_and_masked_channels_only(client, invite):
    _, lien = invite
    r = etat(client, lien)
    assert r.status_code == 200
    e = r.json()
    assert e["etat"] == "ok" and e["medecin"] == "Dr Test Docteur" and e["langue"] == "fr"
    assert e["canaux"] == [{"canal": "sms", "masque": "•••• 4321"}, {"canal": "email", "masque": "j•••@example.com"}]
    texte = r.text.lower()
    assert "dupont" not in texte and "jean" not in texte and TZ not in texte and "0507654321" not in texte
    assert client.get(f"/patient/{lien}").status_code == 200  # the page, the same for every link


@pytest.mark.parametrize("lien", ["a" * 16, "court", "x" * 40, "..%2f..%2fmoi"])
def test_an_unknown_or_malformed_link_is_a_404(client, invite, lien):
    assert etat(client, lien).status_code == 404 and demander_code(client, lien).status_code == 404
    assert connexion(client, lien, "123456").status_code == 404


def test_a_revoked_access_answers_410_everywhere(client, auth, invite):
    pid, lien = invite
    assert client.post(f"/api/patients/{pid}/espace/revoquer", headers=auth).json()["statut"] == "revoque"
    assert etat(client, lien).json()["etat"] == "revoque"
    assert demander_code(client, lien).status_code == 410 and connexion(client, lien, "123456").status_code == 410


# ---------- Code et connexion ----------

def test_the_code_goes_to_the_phone_on_file_and_never_comes_back(client, invite):
    _, lien = invite
    SMS_PARTIS.clear()
    r = demander_code(client, lien)
    assert r.status_code == 200 and r.json()["minutes"] == 10 and "code_demo" not in r.json()
    numero, texte = SMS_PARTIS[-1]
    assert numero == "+972507654321" and re.search(r"\b\d{6}\b", texte)
    assert code_envoye() not in r.text
    a = acces()
    assert a.code_empreinte and code_envoye() not in a.code_empreinte


def test_in_demo_mode_the_code_is_shown_on_screen(client, invite, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    _, lien = invite
    r = demander_code(client, lien)
    assert r.json()["code_demo"] == code_envoye()


def test_the_code_can_go_by_email(client, auth):
    assert choisir(client, auth, "dr.cohen").status_code == 200
    p = creer_patient(client, auth)
    inviter(client, auth, p["id"])
    lien = lien_envoye()
    MAILS_PARTIS.clear()
    assert demander_code(client, lien, "email").status_code == 200
    assert re.search(r"\b\d{6}\b", MAILS_PARTIS[-1])
    assert connexion(client, lien, code_envoye()).status_code == 200


def test_a_channel_the_patient_does_not_have_is_refused(client, auth):
    p = creer_patient(client, auth, email=None, email_accepte=False)
    inviter(client, auth, p["id"])
    lien = lien_envoye()
    r = demander_code(client, lien, "email")
    assert r.status_code == 409 and r.json()["code"] == "serveur.espace_sans_canal"


def test_login_with_the_right_identity_number_and_code(client, invite):
    _, lien = invite
    assert demander_code(client, lien).status_code == 200
    r = connexion(client, lien, code_envoye(), tz="039-337-423")  # saisie avec tirets
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["token"] and corps["langue"] == "fr" and corps["expire_dans"] == 30 * 60 and corps["medecin"] == "Dr Test Docteur"
    a = acces()
    assert a.derniere_connexion is not None and a.connexions == 1 and a.code_empreinte is None
    assert actions().count("espace_connexion") == 1


def test_a_code_works_once_only(client, invite):
    _, lien = invite
    demander_code(client, lien)
    code = code_envoye()
    assert connexion(client, lien, code).status_code == 200
    assert connexion(client, lien, code).status_code == 403


@pytest.mark.parametrize("tz", ["039337424", "12345", "abc", "", "0393374230000"])
def test_a_wrong_identity_number_is_refused_and_counted(client, invite, tz):
    _, lien = invite
    demander_code(client, lien)
    r = connexion(client, lien, code_envoye(), tz=tz)
    assert r.status_code == 403 and r.json()["code"] == "serveur.espace_connexion_refusee"
    assert acces().code_essais == 1


def test_a_wrong_code_is_refused_without_saying_which_part_was_wrong(client, invite):
    _, lien = invite
    demander_code(client, lien)
    juste = code_envoye()
    faux = "000000" if juste != "000000" else "111111"
    a = connexion(client, lien, faux)
    b = connexion(client, lien, juste, tz="039337424")
    assert a.status_code == b.status_code == 403 and a.json()["detail"] == b.json()["detail"]


def test_five_wrong_tries_kill_the_code(client, invite):
    _, lien = invite
    demander_code(client, lien)
    juste = code_envoye()
    faux = "000000" if juste != "000000" else "111111"
    for _ in range(5):
        assert connexion(client, lien, faux).status_code == 403
    r = connexion(client, lien, juste)  # even the right code no longer works
    assert r.status_code == 403 and r.json()["code"] == "serveur.espace_code_perdu"
    demander_code(client, lien)  # il en faut un nouveau
    assert connexion(client, lien, code_envoye()).status_code == 200


def test_an_expired_code_is_refused(client, invite):
    _, lien = invite
    demander_code(client, lien)
    code = code_envoye()
    with SessionLocal() as db:
        a = db.scalars(select(AccesPatient)).one()
        a.code_expire_le = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    r = connexion(client, lien, code)
    assert r.status_code == 403 and r.json()["code"] == "serveur.espace_code_perdu"


def test_login_without_asking_for_a_code_is_refused(client, invite):
    _, lien = invite
    assert connexion(client, lien, "123456").status_code == 403


def test_a_new_code_replaces_the_previous_one(client, invite):
    _, lien = invite
    demander_code(client, lien)
    ancien = code_envoye()
    demander_code(client, lien)
    nouveau = code_envoye()
    if ancien != nouveau:
        assert connexion(client, lien, ancien).status_code == 403
    assert connexion(client, lien, nouveau).status_code == 200


def test_code_requests_are_limited_per_hour(client, invite):
    _, lien = invite
    limite = get_settings().patient_codes_par_heure
    for _ in range(limite):
        assert demander_code(client, lien).status_code == 200
    r = demander_code(client, lien)
    assert r.status_code == 429 and r.json()["code"] == "serveur.espace_code_limite"


def test_too_many_failures_block_the_access_until_the_doctor_invites_again(client, auth, invite):
    pid, lien = invite
    for _ in range(3):
        demander_code(client, lien)
        for _ in range(5):
            connexion(client, lien, "000000")
    a = acces()
    assert a.bloque_le is not None
    assert demander_code(client, lien).status_code == 410 and etat(client, lien).json()["etat"] == "bloque"
    e = client.get(f"/api/patients/{pid}/espace", headers=auth).json()
    assert e["statut"] == "bloque"
    assert inviter(client, auth, pid).json()["statut"] == "invite"  # the doctor reopens
    assert demander_code(client, lien).status_code == 200


def test_the_sms_code_text_has_no_medical_information_and_names_the_validity(client, invite):
    _, lien = invite
    demander_code(client, lien)
    texte = SMS_PARTIS[-1][1].lower()
    assert "10" in texte and "dupont" not in texte and "jean" not in texte


# ---------- Session ----------

def test_the_session_token_opens_the_patient_routes_and_only_those(client, auth, session):
    assert client.get("/api/patient/moi", headers=entete(session)).status_code == 200
    assert client.get("/api/patients", headers=entete(session)).status_code == 401  # not a doctor's token
    assert client.get("/api/auth/me", headers=entete(session)).status_code == 401
    assert client.get("/api/patient/moi", headers=auth).status_code == 401  # a doctor's token does not open the patient's side
    assert client.get("/api/patient/moi").status_code == 401


def test_the_token_is_signed_with_a_key_of_its_own(client, session):
    s = get_settings()
    with pytest.raises(jwt.PyJWTError):
        jwt.decode(session, s.secret_key, algorithms=["HS256"])
    charge = jwt.decode(session, espace_patient.cle_session(), algorithms=["HS256"])
    assert charge["typ"] == "patient" and "sub" in charge and "ver" in charge and "auth" in charge


def test_a_forged_or_tampered_token_is_refused(client, session):
    charge = jwt.decode(session, espace_patient.cle_session(), algorithms=["HS256"])
    faux = jwt.encode(charge, "autre-cle" * 5, algorithm="HS256")
    sans_type = jwt.encode({k: v for k, v in charge.items() if k != "typ"}, espace_patient.cle_session(), algorithm="HS256")
    expire = jwt.encode({**charge, "exp": datetime.now(UTC) - timedelta(seconds=5)}, espace_patient.cle_session(),
                        algorithm="HS256")
    for jeton in (faux, sans_type, expire, session[:-3] + "abc", "n'importe quoi"):
        assert client.get("/api/patient/moi", headers=entete(jeton)).status_code == 401


def test_revoking_ends_the_session_at_once(client, auth, session, invite):
    pid, _ = invite
    assert client.get("/api/patient/moi", headers=entete(session)).status_code == 200
    assert client.post(f"/api/patients/{pid}/espace/revoquer", headers=auth).status_code == 200
    assert client.get("/api/patient/moi", headers=entete(session)).status_code == 401
    assert "espace_revoque" in actions()


def test_a_new_link_ends_sessions_and_old_link_dies(client, auth, session, invite):
    pid, ancien = invite
    r = client.post(f"/api/patients/{pid}/espace/nouveau-lien", headers=auth)
    assert r.status_code == 200 and r.json()["lien"].endswith(lien_envoye()) and lien_envoye() != ancien
    assert client.get("/api/patient/moi", headers=entete(session)).status_code == 401
    assert etat(client, ancien).status_code == 404 and etat(client, lien_envoye()).status_code == 200


def test_the_session_has_a_maximum_length_even_when_renewed(client, session):
    r = client.post("/api/patient/session", headers=entete(session))
    assert r.status_code == 200 and r.json()["token"]
    charge = jwt.decode(session, espace_patient.cle_session(), algorithms=["HS256"])
    vieux = jwt.encode({**charge, "auth": int((datetime.now(UTC) - timedelta(hours=9)).timestamp())},
                       espace_patient.cle_session(), algorithm="HS256")
    assert client.get("/api/patient/moi", headers=entete(vieux)).status_code == 401
    assert client.post("/api/patient/session", headers=entete(vieux)).status_code == 401


def test_renewing_keeps_the_original_login_time(client, session):
    r = client.post("/api/patient/session", headers=entete(session))
    avant = jwt.decode(session, espace_patient.cle_session(), algorithms=["HS256"])["auth"]
    apres = jwt.decode(r.json()["token"], espace_patient.cle_session(), algorithms=["HS256"])["auth"]
    assert avant == apres


def test_logging_out_ends_this_session(client, session):
    assert client.post("/api/patient/deconnexion", headers=entete(session)).status_code == 200
    assert client.get("/api/patient/moi", headers=entete(session)).status_code == 401


def test_the_doctor_screen_shows_status_and_last_login(client, auth, session, invite):
    pid, lien = invite
    e = client.get(f"/api/patients/{pid}/espace", headers=auth).json()
    assert e["statut"] == "actif" and e["connexions"] == 1 and e["derniere_connexion"] and e["lien"].endswith(lien)
    assert e["canaux"] == {"sms": None, "email": None}


def test_the_audit_log_holds_no_content(client, session):
    with SessionLocal() as db:
        lignes = db.scalars(select(AuditLog).where(AuditLog.entity == "acces_patient")).all()
        assert {"espace_invitation", "espace_code", "espace_connexion"} <= {x.action for x in lignes}
        tout = " ".join(f"{x.action} {x.entity}" for x in lignes)
    assert TZ not in tout and "Dupont" not in tout


def test_the_link_is_random_and_long_enough():
    liens = {espace_patient.nouveau_lien() for _ in range(200)}
    assert len(liens) == 200 and all(re.fullmatch(r"[A-Za-z0-9_-]{16}", x) for x in liens)


def test_deleting_the_patient_deletes_the_access(client, auth, invite):
    pid, _ = invite
    assert client.delete(f"/api/patients/{pid}", headers=auth).status_code in (200, 204)
    with SessionLocal() as db:
        assert db.scalars(select(AccesPatient)).all() == []
