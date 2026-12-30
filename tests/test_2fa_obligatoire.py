"""Step 14.3e2: two-factor authentication is MANDATORY for a real account (health data, "high" level of the 2017
regulations). As long as it is not on, the account can open NOTHING except setting it up (and logging out); the demo
and the tests (setting off in conftest) are exempt. Choice of 25/10/2026 (recommended, see ROADMAP)."""

import time

import pyotp
import pytest

from app.config import get_settings
from tests.conftest import make_doctor


@pytest.fixture
def obligatoire(monkeypatch):
    monkeypatch.setenv("DOUBLE_AUTH_OBLIGATOIRE", "true")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def code(secret):
    return pyotp.TOTP(secret).at(time.time())


def test_without_2fa_nothing_opens_except_setup(client, obligatoire):
    auth = make_doctor(client)
    for chemin in ("/api/patients", "/api/audit", "/api/auth/preferences", "/api/auth/photo"):
        r = client.get(chemin, headers=auth)
        assert r.status_code == 403 and r.json()["code"] == "serveur.double_auth_requise", chemin
    assert client.get("/api/auth/me", headers=auth).status_code == 200
    assert client.post("/api/auth/2fa/setup", headers=auth).status_code == 200
    assert client.post("/api/auth/refresh", headers=auth).status_code == 200
    assert client.post("/api/auth/logout", headers=auth).status_code == 204


def test_me_says_2fa_is_required(client, obligatoire):
    auth = make_doctor(client)
    assert client.get("/api/auth/me", headers=auth).json()["double_auth_requise"] is True


def test_after_enabling_2fa_everything_opens(client, obligatoire):
    auth = make_doctor(client)
    s = client.post("/api/auth/2fa/setup", headers=auth).json()
    r = client.post("/api/auth/2fa/enable", json={"code": code(s["secret"])}, headers=auth)
    assert r.status_code == 200, r.text
    nouveau = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/patients", headers=nouveau).status_code == 200
    assert client.get("/api/auth/me", headers=nouveau).json()["double_auth_requise"] is False


def test_disabling_2fa_closes_the_account_again(client, obligatoire):
    auth = make_doctor(client)
    s = client.post("/api/auth/2fa/setup", headers=auth).json()
    r = client.post("/api/auth/2fa/enable", json={"code": code(s["secret"])}, headers=auth).json()
    nouveau = {"Authorization": f"Bearer {r['access_token']}"}
    codes = r["recovery_codes"]
    d = client.post("/api/auth/2fa/disable", json={"password": "motdepasse-solide", "code": codes[0]}, headers=nouveau)
    assert d.status_code == 204
    # The token is revoked by the deactivation or, otherwise, the account is closed again: in both cases, nothing opens.
    auth2 = {"Authorization": "Bearer " + client.post(
        "/api/auth/login", data={"username": "doc@example.com", "password": "motdepasse-solide"}).json()["access_token"]}
    assert client.get("/api/patients", headers=auth2).status_code == 403


def test_demo_mode_is_exempt(client, obligatoire, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    get_settings.cache_clear()
    auth = make_doctor(client)
    assert client.get("/api/patients", headers=auth).status_code == 200
    assert client.get("/api/auth/me", headers=auth).json()["double_auth_requise"] is False


def test_tests_are_exempt_by_default(client):
    auth = make_doctor(client)
    assert client.get("/api/patients", headers=auth).status_code == 200


def test_the_message_exists_in_all_languages():
    import json
    from pathlib import Path

    for f in Path("app/static/langues").glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        for cle in ("serveur.double_auth_requise", "double_auth.obligatoire_titre", "double_auth.obligatoire_texte"):
            assert d.get(cle), (f.name, cle)
