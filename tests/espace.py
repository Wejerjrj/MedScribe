"""Shared tools for the patient space tests (17.9): the space turned on, what goes out by text message and by e-mail
captured, an invited patient, a logged-in patient. The fixtures are imported in each test file."""

import re

import pytest

from app import courriels, sms
from app.config import get_settings
from tests.test_courriels import choisir

TZ = "039337423"
SMS_PARTIS: list[tuple[str, str]] = []
MAILS_PARTIS: list[str] = []
DERNIER: list[str] = []  # the text of the very last message sent, text message or e-mail


@pytest.fixture
def facteurs(monkeypatch):
    """Turns the patient space on and captures everything that goes out (text messages: number + text; e-mails: text)."""
    monkeypatch.setattr(get_settings(), "espace_patient", True)
    SMS_PARTIS.clear()
    MAILS_PARTIS.clear()
    DERNIER.clear()

    def sms_parti(numero, texte):
        SMS_PARTIS.append((numero, texte))
        DERNIER.append(texte)
        return "simule", None

    monkeypatch.setattr(sms, "_transmettre", sms_parti)
    original = courriels._transmettre

    def transmettre(msg, expediteur, destinataire):
        MAILS_PARTIS.append(msg.get_content())
        DERNIER.append(msg.get_content())
        return original(msg, expediteur, destinataire)

    monkeypatch.setattr(courriels, "_transmettre", transmettre)


def creer_patient(client, auth, **champs) -> dict:
    corps = {"nom": "Dupont", "prenom": "Jean", "telephone": "050-765-4321", "telephone_pays": "IL", "sms_accepte": True,
             "email": "jean.dupont@example.com", "email_accepte": True, "numero_identite": TZ, **champs}
    r = client.post("/api/patients", json=corps, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def inviter(client, auth, pid, canal="sms"):
    return client.post(f"/api/patients/{pid}/espace/invitation", json={"canal": canal}, headers=auth)


def lien_envoye() -> str:
    (lien,) = re.findall(r"/patient/([A-Za-z0-9_-]{16})", DERNIER[-1])
    return lien


def code_envoye() -> str:
    (code,) = re.findall(r"\b(\d{6})\b", DERNIER[-1])
    return code


def etat(client, lien):
    return client.get(f"/api/public/patient/{lien}")


def demander_code(client, lien, canal="sms"):
    return client.post(f"/api/public/patient/{lien}/code", json={"canal": canal})


def connexion(client, lien, code, tz=TZ):
    return client.post(f"/api/public/patient/{lien}/connexion", json={"numero_identite": tz, "code": code})


def entete(token) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def invite(client, auth, facteurs):
    """A patient invited by text message (the doctor has their MedScribe mailbox, so e-mail is possible too): (id, link)."""
    assert choisir(client, auth, "dr.cohen").status_code == 200
    p = creer_patient(client, auth)
    assert inviter(client, auth, p["id"]).status_code == 201
    return p["id"], lien_envoye()


@pytest.fixture
def session(client, invite) -> str:
    """The patient has logged in: their session token."""
    _, lien = invite
    assert demander_code(client, lien).status_code == 200
    r = connexion(client, lien, code_envoye())
    assert r.status_code == 200, r.text
    return r.json()["token"]


def connecter(client, auth, pid: int) -> str:
    """Invites the patient `pid` (by text message) then logs them in: the token of their session."""
    assert inviter(client, auth, pid).status_code == 201
    lien = lien_envoye()
    assert demander_code(client, lien).status_code == 200
    r = connexion(client, lien, code_envoye())
    assert r.status_code == 200, r.text
    return r.json()["token"]
