"""Mot de passe oublié : lien par e-mail, usage unique, expiration, pas d'énumération des comptes."""

import json
import re
import sqlite3
from pathlib import Path

import pytest

from app import emails
from app.i18n import t
from app.routers.auth import MESSAGE_OUBLI
from tests.conftest import make_doctor

MDP = "motdepasse-solide"
NOUVEAU = "nouveau-mot-de-passe"


@pytest.fixture
def boite(monkeypatch):
    """Faux service d'e-mails : capture les messages au lieu de les envoyer."""
    recus = []
    monkeypatch.setattr(emails, "envoyer",
                        lambda dest, sujet, texte, langue="fr": recus.append((dest, sujet, texte, langue)) or True)
    return recus


def demander(client, email="doc@example.com"):
    return client.post("/api/auth/password/forgot", json={"email": email})


def jeton_recu(boite) -> str:
    return re.search(r"/#/reinitialiser/([\w-]+)", boite[-1][2]).group(1)


def reinitialiser(client, jeton, mdp=NOUVEAU):
    return client.post("/api/auth/password/reset", json={"token": jeton, "new_password": mdp})


def connexion(client, mdp):
    return client.post("/api/auth/login", data={"username": "doc@example.com", "password": mdp})


def test_same_answer_whether_the_account_exists_or_not(client, auth, boite):
    existe, inconnu = demander(client), demander(client, "inconnu@example.com")
    assert existe.status_code == inconnu.status_code == 202
    assert existe.json() == inconnu.json() == {"detail": t(MESSAGE_OUBLI)}
    assert [dest for dest, *_ in boite] == ["doc@example.com"]  # un seul e-mail, au vrai compte


def test_full_reset_flow(client, auth, boite):
    demander(client)
    _dest, sujet, texte, langue = boite[0]
    assert "Réinitialisation" in sujet and "http://localhost:8000/#/reinitialiser/" in texte and "30 minutes" in texte
    assert texte.startswith("Bonjour Dr Test Docteur,") and langue == "fr"
    assert reinitialiser(client, jeton_recu(boite)).status_code == 204
    assert connexion(client, MDP).status_code == 401
    assert connexion(client, NOUVEAU).status_code == 200
    assert client.get("/api/auth/me", headers=auth).status_code == 401  # anciennes sessions fermées


def test_email_is_written_in_the_language_of_the_account(client, auth, boite):
    """Étape 11.8g-2 : la langue du COMPTE, pas celle de l'écran d'où vient la demande (n'importe qui peut taper une
    adresse ; c'est le médecin qui lit l'e-mail)."""
    client.put("/api/auth/reglages", json={"langue": "he"}, headers=auth)
    client.post("/api/auth/password/forgot", json={"email": "doc@example.com"}, headers={"Accept-Language": "fr"})
    _, sujet, texte, langue = boite[-1]
    he = json.loads((Path(__file__).parent.parent / "app" / "static" / "langues" / "he.json").read_text(encoding="utf-8"))
    assert langue == "he" and sujet == he["email.reinit_sujet"]
    assert texte.startswith("שלום ד״ר Test Docteur,") and "30 דקות" in texte
    assert re.search(r"/#/reinitialiser/[\w-]+", texte)  # le lien, intact
    assert reinitialiser(client, jeton_recu(boite)).status_code == 204


def test_link_works_only_once(client, auth, boite):
    demander(client)
    jeton = jeton_recu(boite)
    assert reinitialiser(client, jeton).status_code == 204
    assert reinitialiser(client, jeton, "encore-un-autre-mdp").status_code == 400


def test_expired_link_is_refused(client, auth, boite, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "password_reset_minutes", -1)  # déjà expiré à l'émission
    demander(client)
    r = reinitialiser(client, jeton_recu(boite))
    assert r.status_code == 400 and "expiré" in r.json()["detail"]


def test_new_request_invalidates_the_previous_link(client, auth, boite):
    demander(client)
    ancien = jeton_recu(boite)
    demander(client)
    assert reinitialiser(client, ancien).status_code == 400
    assert reinitialiser(client, jeton_recu(boite)).status_code == 204


def test_invalid_or_weak_input(client, auth, boite):
    assert reinitialiser(client, "x" * 43).status_code == 400
    demander(client)
    assert reinitialiser(client, jeton_recu(boite), "court").status_code == 422


def test_token_is_never_stored_in_clear(client, auth, boite):
    from app.database import engine

    demander(client)
    stocke = sqlite3.connect(engine.url.database).execute("select reset_token_hash from doctors").fetchone()[0]
    assert stocke and jeton_recu(boite) not in stocke and len(stocke) == 64


def test_reset_unlocks_the_account_but_keeps_two_factor(client, auth, boite):
    import pyotp

    secret = client.post("/api/auth/2fa/setup", headers=auth).json()["secret"]
    client.post("/api/auth/2fa/enable", json={"code": pyotp.TOTP(secret).now()}, headers=auth)
    for _ in range(5):
        connexion(client, "faux")  # compte verrouillé
    demander(client)
    reinitialiser(client, jeton_recu(boite))
    r = connexion(client, NOUVEAU)
    assert r.status_code == 401 and "double authentification" in r.json()["detail"]  # verrou levé, 2FA exigée


def test_reset_is_traced(client, auth, boite):
    demander(client)
    reinitialiser(client, jeton_recu(boite))
    h = {"Authorization": "Bearer " + connexion(client, NOUVEAU).json()["access_token"]}
    actions = [a["action"] for a in client.get("/api/audit", headers=h).json()]
    assert "password_reset_requested" in actions and "password_reset" in actions


def test_other_doctors_are_not_affected(client, auth, boite):
    autre = make_doctor(client, "autre@example.com")
    demander(client)
    reinitialiser(client, jeton_recu(boite))
    assert client.get("/api/auth/me", headers=autre).status_code == 200


# ---------- Module d'envoi (SMTP) ----------

def test_no_smtp_configured_sends_nothing(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "smtp_host", None)
    assert emails.envoyer("a@b.fr", "Sujet", "Texte") is False


def test_smtp_sending(monkeypatch):
    from app.config import get_settings

    envois = []

    class FauxSMTP:
        def __init__(self, hote, port, timeout):
            envois.append(("connexion", hote, port))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            envois.append(("starttls",))

        def login(self, user, mdp):
            envois.append(("login", user))

        def send_message(self, msg, **enveloppe):
            envois.append(("envoi", msg["To"], msg["Subject"], msg["Content-Language"]))

    s = get_settings()
    monkeypatch.setattr(s, "smtp_host", "smtp.exemple.fr")
    monkeypatch.setattr(s, "smtp_user", "compte")
    monkeypatch.setattr(emails.smtplib, "SMTP", FauxSMTP)
    assert emails.envoyer("doc@example.com", "Sujet", "Texte", "ar") is True
    assert envois == [("connexion", "smtp.exemple.fr", 587), ("starttls",), ("login", "compte"),
                      ("envoi", "doc@example.com", "Sujet", "ar")]  # langue annoncée au logiciel de messagerie
