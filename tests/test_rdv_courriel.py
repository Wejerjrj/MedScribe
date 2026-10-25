"""Étape 16.5e2 : confirmation et rappel de rendez-vous par e-mail, depuis la boîte MedScribe du médecin.

Seulement au patient qui a donné son accord aux e-mails (case cochée par le médecin, datée) ; jamais d'information
médicale (ni motif ni diagnostic) ; dans la langue du patient ; à l'heure du cabinet. Confirmation : le médecin clique
dans l'agenda. Rappel : la tâche de chaque heure (`rappels.envoyer_rappels`) envoie un e-mail seulement quand le SMS ne
peut pas partir (pas d'accord SMS, numéro fixe...) : jamais deux rappels pour un même rendez-vous."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import emails, rappels
from app.config import get_settings
from app.database import SessionLocal
from app.models import AuditLog, Courriel, Message, RendezVous
from tests.conftest import make_doctor
from tests.test_courriels import DOMAINE, choisir
from tests.test_courriels_envoi import FauxSMTP
from tests.test_rappels import MAINTENANT, creer_rdv, heure_figee  # noqa: F401  (fixture de l'heure)

MOTIF = "Contrôle du diabète"


@pytest.fixture
def boite(client, auth):
    assert choisir(client, auth, "dr.cohen").status_code == 200


def creer_patient(client, auth, **champs) -> dict:
    corps = {"nom": "Cohen", "prenom": "Dana", "email": "dana.cohen@example.com", "email_accepte": True, **champs}
    r = client.post("/api/patients", json=corps, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def confirmer(client, auth, rid):
    return client.post(f"/api/rdv/{rid}/confirmation", headers=auth)


def envoyes() -> list[Courriel]:
    with SessionLocal() as db:
        return list(db.scalars(select(Courriel).where(Courriel.sens == "envoye").order_by(Courriel.id)))


DEMAIN_10H = MAINTENANT + timedelta(days=1, hours=-1)  # vendredi 16 octobre, 10 h à Tel-Aviv (7 h UTC)


# ---------- Confirmation ----------

def test_confirmation_is_sent_without_medical_information(client, auth, boite):
    p = creer_patient(client, auth)
    rid = creer_rdv(client, auth, DEMAIN_10H, p["id"], motif=MOTIF)
    r = confirmer(client, auth, rid)
    assert r.status_code == 201, r.text
    assert r.json()["envoi"] == "simule"
    (c,) = envoyes()
    assert c.genre == "confirmation_rdv" and c.patient_id == p["id"] and c.destinataire == "dana.cohen@example.com"
    assert c.expediteur == f"dr.cohen@{DOMAINE}"
    tout = c.sujet + c.texte
    assert "Dana" in c.texte and "16 octobre" in tout and "10:00" in tout and "Dr Test Docteur" in c.texte
    assert "12 rue Rothschild" in c.texte and "+972 3-609-1234" in c.texte
    assert "diabète" not in tout.lower() and "Contrôle" not in tout


def test_confirmation_in_the_patient_language(client, auth, boite):
    p = creer_patient(client, auth, langue_messages="he")
    r = confirmer(client, auth, creer_rdv(client, auth, DEMAIN_10H, p["id"]))
    assert r.status_code == 201
    (c,) = envoyes()
    assert "אוקטובר" in c.sujet + c.texte and "ד״ר" in c.texte


@pytest.mark.parametrize("champs, code", [({"email_accepte": False}, "serveur.courriel_sans_accord"),
                                          ({"email": None, "email_accepte": False}, "serveur.courriel_sans_adresse")])
def test_confirmation_needs_the_patient_agreement_and_address(client, auth, boite, champs, code):
    p = creer_patient(client, auth, **champs)
    r = confirmer(client, auth, creer_rdv(client, auth, DEMAIN_10H, p["id"]))
    assert r.status_code == 409 and r.json()["code"] == code
    assert envoyes() == []


def test_confirmation_needs_a_patient_with_a_file(client, auth, boite):
    rid = creer_rdv(client, auth, DEMAIN_10H, None, nom_libre="M. Leroy (nouveau patient)")
    r = confirmer(client, auth, rid)
    assert r.status_code == 409 and r.json()["code"] == "serveur.rdv_sans_patient"


def test_confirmation_needs_the_doctor_address(client, auth):
    p = creer_patient(client, auth)
    r = confirmer(client, auth, creer_rdv(client, auth, DEMAIN_10H, p["id"]))
    assert r.status_code == 409 and r.json()["code"] == "serveur.pas_d_adresse"


def test_confirmation_of_a_past_appointment_is_refused(client, auth, boite, monkeypatch):
    p = creer_patient(client, auth)
    rid = creer_rdv(client, auth, DEMAIN_10H, p["id"])
    from app.routers import agenda
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: (DEMAIN_10H + timedelta(hours=2)).astimezone(fuseau))
    r = confirmer(client, auth, rid)
    assert r.status_code == 409 and r.json()["code"] == "serveur.rdv_passe"


def test_another_doctor_appointment_is_a_404(client, auth, boite):
    p = creer_patient(client, auth)
    rid = creer_rdv(client, auth, DEMAIN_10H, p["id"])
    autre = make_doctor(client, "autre@example.com")
    choisir(client, autre, "dr.levi")
    assert confirmer(client, autre, rid).status_code == 404
    assert envoyes() == []


def test_confirmation_is_logged_without_content(client, auth, boite):
    p = creer_patient(client, auth)
    confirmer(client, auth, creer_rdv(client, auth, DEMAIN_10H, p["id"]))
    with SessionLocal() as db:
        assert [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity == "courriel"))] == \
            ["courriel_simule"]


# ---------- Rappel 24 h avant ----------

def lancer() -> dict:
    with SessionLocal() as db:
        return rappels.envoyer_rappels(db, MAINTENANT)


def test_reminder_goes_by_email_when_no_sms_is_possible(client, auth, boite):
    p = creer_patient(client, auth)  # pas de téléphone, pas d'accord SMS
    rid = creer_rdv(client, auth, DEMAIN_10H, p["id"], motif=MOTIF)
    bilan = lancer()
    assert bilan["envoyes"] == 1 and bilan["par_courriel"] == 1
    (c,) = envoyes()
    assert c.genre == "rappel_rdv" and "demain" in c.texte and "10:00" in c.texte and "diabète" not in c.texte.lower()
    with SessionLocal() as db:
        assert db.get(RendezVous, rid).rappel_pour is not None
    assert lancer()["envoyes"] == 0  # une seule fois


def test_reminder_by_sms_only_when_both_are_possible(client, auth, boite):
    p = creer_patient(client, auth, telephone="054-412-3456", telephone_pays="IL", sms_accepte=True)
    creer_rdv(client, auth, DEMAIN_10H, p["id"])
    assert lancer()["envoyes"] == 1
    with SessionLocal() as db:
        assert db.query(Message).count() == 1
    assert envoyes() == []


def test_no_reminder_without_any_agreement(client, auth, boite):
    p = creer_patient(client, auth, email_accepte=False)
    creer_rdv(client, auth, DEMAIN_10H, p["id"])
    assert lancer() == {"envoyes": 0, "par_courriel": 0, "ignores": 1}
    assert envoyes() == []


def test_failed_email_reminder_is_retried_next_hour(client, auth, boite, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "courriel_envoi", "smtp")
    monkeypatch.setattr(s, "smtp_host", "smtp.exemple.co.il")
    monkeypatch.setattr(emails.smtplib, "SMTP", FauxSMTP)
    FauxSMTP.remis, FauxSMTP.enveloppes, FauxSMTP.panne = [], [], True
    p = creer_patient(client, auth)
    rid = creer_rdv(client, auth, DEMAIN_10H, p["id"])
    assert lancer()["envoyes"] == 0
    with SessionLocal() as db:
        assert db.get(RendezVous, rid).rappel_pour is None
    FauxSMTP.panne = False
    assert lancer()["envoyes"] == 1
    (msg,) = FauxSMTP.remis
    assert msg["Auto-Submitted"] == "auto-generated"  # les répondeurs automatiques ne répondent pas
    assert [c.envoi for c in envoyes()] == ["echec", "envoye"]


def test_automatic_reminders_are_kept_but_never_shown(client, auth, boite):
    """Étape 12.2 (propriétaire) : « tout se passe en arrière-plan, le site ne doit rien voir » : le rappel par e-mail est
    gardé (preuve, export) mais n'apparaît pas dans « Envoyés » ; une confirmation demandée par le médecin, si."""
    p = creer_patient(client, auth)
    rid = creer_rdv(client, auth, DEMAIN_10H, p["id"])
    lancer()
    confirmer(client, auth, rid)
    assert [c.genre for c in envoyes()] == ["rappel_rdv", "confirmation_rdv"]
    liste = client.get("/api/messagerie", params={"dossier": "envoyes"}, headers=auth).json()["courriels"]
    assert [c["genre"] for c in liste] == ["confirmation_rdv"]
