"""Double authentification (TOTP) : activation, connexion, codes de secours, anti-rejeu, désactivation."""

import sqlite3
import time

import pyotp
import pytest

from app import totp
from app.i18n import t
from app.routers.auth import CODE_INVALIDE, CODE_REQUIS

MDP = "motdepasse-solide"


def connexion(client, otp=None, mot_de_passe=MDP):
    data = {"username": "doc@example.com", "password": mot_de_passe}
    if otp is not None:
        data["otp"] = otp
    return client.post("/api/auth/login", data=data)


def code(secret, decalage_s=0):
    """Ce qu'afficherait l'application d'authentification (décalage : « dans 30 s »)."""
    return pyotp.TOTP(secret).at(time.time() + decalage_s)


@pytest.fixture
def secret(client, auth):
    return client.post("/api/auth/2fa/setup", headers=auth).json()["secret"]


@pytest.fixture
def codes_secours(client, auth, secret):
    """2FA activée ; renvoie les codes de secours. Le code d'activation (pas actuel) est déjà consommé.
    L'activation révoque les autres sessions : `auth` est mis à jour avec le nouveau jeton renvoyé."""
    r = client.post("/api/auth/2fa/enable", json={"code": code(secret)}, headers=auth).json()
    auth["Authorization"] = "Bearer " + r["access_token"]
    return r["recovery_codes"]


def test_setup_gives_a_qr_code_but_does_not_enable_yet(client, auth):
    r = client.post("/api/auth/2fa/setup", headers=auth).json()
    assert r["qr_code"].startswith("data:image/svg+xml;base64,")
    assert r["otpauth_uri"].startswith("otpauth://totp/MedScribe:doc%40example.com") and "issuer=MedScribe" in r["otpauth_uri"]
    assert client.get("/api/auth/me", headers=auth).json()["totp_enabled"] is False
    assert connexion(client).status_code == 200  # tant que le 1er code n'est pas validé, rien ne change


def test_enable_requires_a_valid_first_code(client, auth, secret):
    assert client.post("/api/auth/2fa/enable", json={"code": "000000"}, headers=auth).status_code == 400
    r = client.post("/api/auth/2fa/enable", json={"code": code(secret)}, headers=auth)
    codes = r.json()["recovery_codes"]
    assert r.status_code == 200 and len(codes) == 10 and len(set(codes)) == 10
    assert all(len(c) == 9 and c[4] == "-" for c in codes)
    # Les sessions ouvertes avec le seul mot de passe sont fermées ; celle-ci continue avec le nouveau jeton.
    assert client.get("/api/auth/me", headers=auth).status_code == 401
    nouveau = {"Authorization": "Bearer " + r.json()["access_token"]}
    assert client.get("/api/auth/me", headers=nouveau).json()["totp_enabled"] is True


def test_login_requires_the_code_once_enabled(client, auth, secret, codes_secours):
    r = connexion(client)
    # Code stable reconnu par l'interface (étape 11.8g), message traduit (français par défaut).
    assert r.status_code == 401 and r.json()["code"] == CODE_REQUIS and r.json()["detail"] == t(CODE_REQUIS)
    suivant = code(secret, 30)
    assert connexion(client, suivant).status_code == 200
    rejeu = connexion(client, suivant)  # code intercepté puis rejoué
    assert rejeu.status_code == 401 and rejeu.json()["code"] == CODE_INVALIDE


def test_wrong_codes_lock_the_account(client, auth, secret, codes_secours):
    for _ in range(5):
        assert connexion(client, "123456").status_code == 401
    # Verrouillé : même un bon code est refusé. 1 000 000 de codes possibles, 5 essais par quart d'heure.
    assert connexion(client, code(secret, 30)).status_code == 401


def test_recovery_code_works_once(client, auth, codes_secours):
    secours = codes_secours[0].lower()  # saisi en minuscules : accepté
    assert connexion(client, secours).status_code == 200
    assert connexion(client, secours).status_code == 401  # usage unique
    assert connexion(client, codes_secours[1]).status_code == 200
    actions = [a["action"] for a in client.get("/api/audit", headers=auth).json()]
    assert actions.count("2fa_recovery_code_used") == 2 and "2fa_enabled" in actions


def test_disable_requires_password_and_code(client, auth, secret, codes_secours):
    h = {"Authorization": "Bearer " + connexion(client, code(secret, 30)).json()["access_token"]}
    faux = client.post("/api/auth/2fa/disable", json={"password": "faux", "code": code(secret, -30)}, headers=h)
    assert faux.status_code == 400
    assert client.post("/api/auth/2fa/disable", json={"password": MDP, "code": "000000"}, headers=h).status_code == 400
    ok = client.post("/api/auth/2fa/disable", json={"password": MDP, "code": codes_secours[0]}, headers=h)
    assert ok.status_code == 204 and connexion(client).status_code == 200  # plus de code demandé


def test_cannot_setup_twice_once_enabled(client, auth, codes_secours):
    assert client.post("/api/auth/2fa/setup", headers=auth).status_code == 409


def test_secret_and_recovery_codes_are_not_stored_in_clear(client, auth, secret, codes_secours):
    from app.database import engine

    brut = sqlite3.connect(engine.url.database)
    secret_stocke, codes_stockes = brut.execute("select totp_secret, totp_recovery_codes from doctors").fetchone()
    assert secret not in secret_stocke  # chiffré
    assert all(c not in codes_stockes and c.replace("-", "") not in codes_stockes for c in codes_secours)


# ---------- Module totp ----------

def test_code_tolerates_30_seconds_of_clock_drift():
    s = totp.nouveau_secret()
    maintenant = 1_800_000_000
    for decalage in (-30, 0, 30):
        assert totp.verifier_code(s, pyotp.TOTP(s).at(maintenant + decalage), None, maintenant) is not None
    assert totp.verifier_code(s, pyotp.TOTP(s).at(maintenant + 90), None, maintenant) is None


@pytest.mark.parametrize("saisie", ["", "12345", "1234567", "abcdef", "12 34 5x"])
def test_malformed_codes_are_rejected(saisie):
    assert totp.verifier_code(totp.nouveau_secret(), saisie, None) is None


def test_recovery_code_matching_ignores_case_and_dash():
    c = totp.nouveaux_codes_de_secours(1)[0]
    empreintes = [totp.empreinte(c)]
    assert totp.consommer_code_de_secours(empreintes, c.lower().replace("-", " ")) == []
    assert totp.consommer_code_de_secours(empreintes, "AAAA-AAAA") is None
