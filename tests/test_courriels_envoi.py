"""Étape 16.5e1 : l'envoi réel des e-mails de la boîte MedScribe du médecin.

Un seul point d'envoi (`courriels.envoyer`) : depuis l'adresse MedScribe ACTIVE du médecin (son nom affiché), jamais de
« Répondre à » (les réponses reviennent dans sa boîte), texte seul, limites par médecin et par destinataire sur 24 heures,
historique chiffré, journal sans contenu. Trois façons d'envoyer (`COURRIEL_ENVOI`) : simulation (défaut, rien ne part),
SMTP, ou l'API d'Amazon SES (à Tel-Aviv, SES n'a pas de SMTP : étude 16.5a), signée AWS v4. Un envoi qui échoue est
gardé « echec », jamais perdu en silence."""

import base64
import email
import json
import logging
from datetime import UTC, datetime, timedelta
from email import policy
from typing import ClassVar

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select, text

from app import courriels, emails, ses
from app.config import Settings, get_settings
from app.database import SessionLocal, engine
from app.models import AuditLog, Courriel, Doctor
from tests.test_courriels import DOMAINE, choisir, creer_patient, entrant, mon_id, recevoir, tous


@pytest.fixture
def boite(client, auth):
    assert choisir(client, auth, "dr.cohen").status_code == 200
    return mon_id(client, auth)


def recu(client, auth, **kw) -> int:
    avant = {c.id for c in tous()}
    assert recevoir(entrant(**kw)).livres == 1
    (nouveau,) = [c.id for c in tous() if c.id not in avant]
    return nouveau


def repondre(client, auth, cid, texte="Oui, venez jeudi à 10 h."):
    return client.post(f"/api/messagerie/{cid}/reponse", json={"texte": texte}, headers=auth)


def envoyes() -> list[Courriel]:
    return [c for c in tous() if c.sens == "envoye"]


def actions() -> list[str]:
    with SessionLocal() as db:
        return [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity == "courriel")
                                             .order_by(AuditLog.id))]


class FauxSMTP:
    """Retient les messages remis ; `panne` = le serveur refuse."""
    remis: ClassVar[list] = []
    enveloppes: ClassVar[list] = []
    panne = False

    def __init__(self, hote, port, timeout=None):
        self.hote, self.port = hote, port

    def __enter__(self):
        if FauxSMTP.panne:
            raise OSError("connexion refusée")
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        pass

    def login(self, *a):
        pass

    def send_message(self, msg, from_addr=None, to_addrs=None):
        FauxSMTP.remis.append(msg)
        FauxSMTP.enveloppes.append((from_addr, to_addrs))


@pytest.fixture
def smtp(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "courriel_envoi", "smtp")
    monkeypatch.setattr(s, "smtp_host", "smtp.exemple.co.il")
    monkeypatch.setattr(emails.smtplib, "SMTP", FauxSMTP)
    FauxSMTP.remis, FauxSMTP.enveloppes, FauxSMTP.panne = [], [], False
    return FauxSMTP


@pytest.fixture
def aws(monkeypatch):
    """Faux serveur d'Amazon SES : retient chaque requête ; `reponse` = ce qu'il répond."""
    s = get_settings()
    monkeypatch.setattr(s, "courriel_envoi", "ses")
    monkeypatch.setattr(s, "ses_access_key_id", "AKIDEXEMPLE")
    monkeypatch.setattr(s, "ses_secret_access_key", "secret-exemple")
    etat = {"requetes": [], "reponse": (200, {"MessageId": "0100-abc-000"})}

    def handler(request: httpx.Request) -> httpx.Response:
        etat["requetes"].append(request)
        statut, corps = etat["reponse"]
        return httpx.Response(statut, json=corps)

    monkeypatch.setattr(ses, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler), timeout=10))
    return etat


def message_remis(raw: bytes) -> email.message.EmailMessage:
    return email.message_from_bytes(raw, policy=policy.default)


# ---------- Simulation (défaut) ----------

def test_simulation_is_the_default_and_sends_nothing(client, auth, boite, monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("rien ne doit partir en simulation")

    monkeypatch.setattr(emails.smtplib, "SMTP", interdit)
    monkeypatch.setattr(ses, "envoyer", interdit)
    creer_patient(client, auth)
    r = repondre(client, auth, recu(client, auth))
    assert r.status_code == 201, r.text
    assert r.json()["envoi"] == "simule"
    (c,) = envoyes()
    assert c.envoi == "simule" and c.genre == "reponse" and c.reference is None
    assert "courriel_simule" in actions()


# ---------- SMTP ----------

def test_smtp_sends_from_the_doctor_address_with_his_name_and_no_reply_to(client, auth, boite, smtp):
    creer_patient(client, auth)
    r = repondre(client, auth, recu(client, auth, repondre_a="pirate@ailleurs.example"))
    assert r.status_code == 201 and r.json()["envoi"] == "envoye"
    (msg,) = smtp.remis
    assert msg["From"] == f"Test Docteur <dr.cohen@{DOMAINE}>"
    assert msg["To"] == "dana.cohen@example.com"  # le « De : » vérifié, jamais le « Répondre à »
    assert msg["Reply-To"] is None and msg["Subject"] == "Re: Rendez-vous"
    assert msg["Message-ID"].endswith(f"@{DOMAINE}>") and msg["Content-Language"] == "fr"
    assert msg.get_content_type() == "text/plain" and "jeudi à 10 h" in msg.get_content()
    assert smtp.enveloppes == [(f"dr.cohen@{DOMAINE}", ["dana.cohen@example.com"])]  # enveloppe imposée
    (c,) = envoyes()
    assert c.envoi == "envoye" and c.reference == msg["Message-ID"]
    assert actions()[-1] == "courriel_envoye"


def test_smtp_failure_is_kept_as_failed_and_logged_without_content(client, auth, boite, smtp, caplog):
    smtp.panne = True
    creer_patient(client, auth)
    with caplog.at_level(logging.INFO):
        r = repondre(client, auth, recu(client, auth), texte="Votre glycémie est trop haute.")
    assert r.status_code == 201 and r.json()["envoi"] == "echec"
    (c,) = envoyes()
    assert c.envoi == "echec" and c.texte == "Votre glycémie est trop haute."  # gardé : le médecin voit l'échec
    assert actions()[-1] == "courriel_echec"
    journal = " ".join(r.getMessage() for r in caplog.records)
    assert "glycémie" not in journal and "dana" not in journal.lower()


# ---------- Amazon SES (API) ----------

def test_ses_api_is_called_signed_with_the_raw_message(client, auth, boite, aws):
    creer_patient(client, auth)
    r = repondre(client, auth, recu(client, auth))
    assert r.status_code == 201 and r.json()["envoi"] == "envoye"
    (req,) = aws["requetes"]
    assert req.method == "POST"
    assert str(req.url) == "https://email.il-central-1.amazonaws.com/v2/email/outbound-emails"
    autorisation = req.headers["authorization"]
    assert autorisation.startswith("AWS4-HMAC-SHA256 Credential=AKIDEXEMPLE/")
    assert "/il-central-1/ses/aws4_request" in autorisation and "SignedHeaders=content-type;host;x-amz-date" in autorisation
    corps = json.loads(req.content)
    assert corps["FromEmailAddress"] == f"dr.cohen@{DOMAINE}"
    assert corps["Destination"] == {"ToAddresses": ["dana.cohen@example.com"]}
    msg = message_remis(base64.b64decode(corps["Content"]["Raw"]["Data"]))
    assert msg["From"] == f"Test Docteur <dr.cohen@{DOMAINE}>" and "jeudi à 10 h" in msg.get_content()
    assert "secret-exemple" not in req.content.decode() and "secret-exemple" not in autorisation
    (c,) = envoyes()
    assert c.envoi == "envoye" and c.reference == "0100-abc-000"


@pytest.mark.parametrize("reponse", [(400, {"message": "Email address is not verified."}), (503, {}),
                                     (200, {"autre": "chose"})])
def test_ses_refusal_is_a_failure(client, auth, boite, aws, reponse):
    aws["reponse"] = reponse
    creer_patient(client, auth)
    assert repondre(client, auth, recu(client, auth)).json()["envoi"] == "echec"
    assert envoyes()[0].envoi == "echec"


def test_ses_network_error_is_a_failure(client, auth, boite, aws, monkeypatch):
    def coupe(request):
        raise httpx.ConnectError("injoignable")

    monkeypatch.setattr(ses, "_client", lambda: httpx.Client(transport=httpx.MockTransport(coupe)))
    creer_patient(client, auth)
    assert repondre(client, auth, recu(client, auth)).json()["envoi"] == "echec"


# Exemples officiels de la signature AWS v4 (suite de tests « aws-sig-v4-test-suite » : get-vanilla, post-vanilla ;
# guide IAM « Signature Version 4 » : ListUsers), clé d'exemple publiée par AWS.
CLE_ID, CLE = "AKIDEXAMPLE", "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"
QUAND = datetime(2015, 8, 30, 12, 36, tzinfo=UTC)


@pytest.mark.parametrize("methode, url, entetes, corps, region, service, signature", [
    ("GET", "https://example.amazonaws.com/", {}, b"", "us-east-1", "service",
     "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31"),
    ("POST", "https://example.amazonaws.com/", {}, b"", "us-east-1", "service",
     "5da7c1a2acd57cee7505fc6676e4e544621c30862966e37dddb68e92efbe5d6b"),
    ("GET", "https://iam.amazonaws.com/?Action=ListUsers&Version=2010-05-08",
     {"content-type": "application/x-www-form-urlencoded; charset=utf-8"}, b"", "us-east-1", "iam",
     "5d672d79c15b13162d9279b0855cfba6789a8edb4c82c400e06b5924a6f2b5d7"),
])
def test_signature_v4_matches_the_official_aws_examples(methode, url, entetes, corps, region, service, signature):
    signes = ses.signer(methode, url, entetes, corps, CLE_ID, CLE, region, service, QUAND)
    assert signes["x-amz-date"] == "20150830T123600Z"
    assert signes["authorization"].endswith(f"Signature={signature}")
    assert f"Credential={CLE_ID}/20150830/{region}/{service}/aws4_request" in signes["authorization"]


# ---------- Limites ----------

def test_daily_limit_per_doctor(client, auth, boite, monkeypatch):
    monkeypatch.setattr(get_settings(), "courriels_envoyes_par_jour", 2)
    creer_patient(client, auth)
    cid = recu(client, auth)
    assert repondre(client, auth, cid).status_code == 201
    assert repondre(client, auth, cid).status_code == 201
    r = repondre(client, auth, cid)
    assert r.status_code == 429 and r.json()["code"] == "serveur.courriel_limite"
    assert len(envoyes()) == 2  # rien d'enregistré pour l'envoi refusé


def test_daily_limit_per_recipient(client, auth, boite, monkeypatch):
    monkeypatch.setattr(get_settings(), "courriels_envoyes_par_destinataire", 1)
    creer_patient(client, auth)
    creer_patient(client, auth, email="avi.levi@example.com", prenom="Avi", nom="Levi")
    dana, avi = recu(client, auth), recu(client, auth, expediteur="avi.levi@example.com")
    assert repondre(client, auth, dana).status_code == 201
    r = repondre(client, auth, dana)
    assert r.status_code == 429 and r.json()["code"] == "serveur.courriel_limite_destinataire"
    assert repondre(client, auth, avi).status_code == 201  # un autre destinataire n'est pas touché


def test_limits_only_count_the_last_24_hours(client, auth, boite, monkeypatch):
    monkeypatch.setattr(get_settings(), "courriels_envoyes_par_destinataire", 1)
    creer_patient(client, auth)
    cid = recu(client, auth)
    assert repondre(client, auth, cid).status_code == 201
    with SessionLocal() as db:
        for c in db.scalars(select(Courriel).where(Courriel.sens == "envoye")):
            c.created_at = datetime.now(UTC) - timedelta(hours=25)
        db.commit()
    assert repondre(client, auth, cid).status_code == 201


def test_another_doctor_sendings_do_not_count(client, auth, boite, monkeypatch):
    monkeypatch.setattr(get_settings(), "courriels_envoyes_par_jour", 1)
    from tests.conftest import make_doctor

    autre = make_doctor(client, "autre@example.com")
    assert choisir(client, autre, "dr.levi").status_code == 200
    client.post("/api/patients", json={"nom": "Cohen", "prenom": "Dana", "email": "dana.cohen@example.com"},
                headers=autre)
    creer_patient(client, auth)
    a = recu(client, auth)
    b = recu(client, autre, a="dr.levi")
    assert repondre(client, autre, b).status_code == 201
    assert repondre(client, auth, a).status_code == 201


# ---------- Ce qui est gardé ----------

def test_sent_email_is_encrypted_with_a_recipient_fingerprint(client, auth, boite, smtp):
    creer_patient(client, auth)
    repondre(client, auth, recu(client, auth), texte="Venez à jeun demain.")
    with engine.connect() as conn:
        brut = conn.execute(text("SELECT destinataire, texte, sujet, destinataire_empreinte FROM courriels "
                                 "WHERE sens = 'envoye'")).one()
    assert "dana" not in brut[0].lower() and "jeun" not in brut[1] and "Rendez" not in brut[2]
    assert len(brut[3]) == 64


def test_envoyer_refuses_without_an_active_address(client, auth, boite):
    choisir(client, auth, "cabinet.cohen")
    with SessionLocal() as db:
        doctor = db.get(Doctor, boite)
        from app.models import AdresseMessagerie
        for a in db.scalars(select(AdresseMessagerie)):
            a.active = False
        db.flush()
        with pytest.raises(courriels.EnvoiRefuse) as e:
            courriels.envoyer(db, doctor, destinataire="dana.cohen@example.com", sujet="x", texte="y", genre="reponse")
    assert e.value.code == "serveur.pas_d_adresse"


@pytest.mark.parametrize("adresse", ["pas-une-adresse", "a@b", "dana@example.com\r\nBcc: x@y.z", ""])
def test_envoyer_refuses_an_invalid_recipient(client, auth, boite, adresse):
    with SessionLocal() as db, pytest.raises(courriels.EnvoiRefuse):
        courriels.envoyer(db, db.get(Doctor, boite), destinataire=adresse, sujet="x", texte="y", genre="reponse")


def test_doctor_name_cannot_inject_a_header(client, auth, boite, smtp):
    with SessionLocal() as db:
        doctor = db.get(Doctor, boite)
        doctor.full_name = "Dr Cohen\r\nBcc: espion@example.com"
        c = courriels.envoyer(db, doctor, destinataire="dana.cohen@example.com", sujet="Bonjour\nBcc: x@y.z",
                              texte="y", genre="reponse")
        db.commit()
        assert c.envoi == "envoye"
    (msg,) = smtp.remis
    assert msg["Bcc"] is None and "\n" not in msg["From"] and "\n" not in msg["Subject"]


# ---------- Réglages ----------

def test_settings_refuse_an_incomplete_sending_backend():
    base = {"secret_key": "k" * 40, "encryption_key": get_settings().encryption_key}
    with pytest.raises(ValidationError):
        Settings(**base, courriel_envoi="smtp", smtp_host=None)
    with pytest.raises(ValidationError):
        Settings(**base, courriel_envoi="ses", ses_access_key_id=None, ses_secret_access_key=None)
    assert Settings(**base, courriel_envoi="ses", ses_access_key_id="A", ses_secret_access_key="B").ses_region \
        == "il-central-1"
