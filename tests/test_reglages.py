"""Step 11.6: "Settings" page (⚙️ icon at the top left): appearance (automatic / light / dark, kept on the doctor's
account), security (password, two-factor authentication, moved from "My account"), language (active at step 11.7)."""

import re
from pathlib import Path

import pytest

from tests.interface import source_js
from tests.test_jarvis import journal

STATIC = Path(__file__).parent.parent / "app" / "static"


def corps_de(source: str, signature: str) -> str:
    debut = source.index(signature)
    return source[debut:source.index("\n}\n", debut)]


# ---------- Server: the theme is kept on the account ----------

def test_theme_is_automatic_by_default(client, auth):
    assert client.get("/api/auth/me", headers=auth).json()["theme"] == "auto"


@pytest.mark.parametrize("theme", ["clair", "sombre", "auto"])
def test_theme_is_saved_on_the_account(client, auth, theme):
    r = client.put("/api/auth/reglages", json={"theme": theme}, headers=auth)
    assert r.status_code == 200 and r.json()["theme"] == theme
    assert client.get("/api/auth/me", headers=auth).json()["theme"] == theme
    assert "update_reglages" in [a["action"] for a in journal(client, auth)]


@pytest.mark.parametrize("corps", [{"theme": "rose"}, {"theme": ""}, {}])
def test_unknown_theme_is_refused(client, auth, corps):
    assert client.put("/api/auth/reglages", json=corps, headers=auth).status_code == 422
    assert client.get("/api/auth/me", headers=auth).json()["theme"] == "auto"


def test_settings_require_login(client):
    assert client.put("/api/auth/reglages", json={"theme": "sombre"}).status_code == 401


# ---------- Interface ----------

def test_dark_mode_has_a_single_source():
    """The CSS no longer reads the computer's setting directly: only data-theme, set by app.js (which follows the device
    in automatic mode). Otherwise a forced "Light" would stay dark on a computer in dark mode."""
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "prefers-color-scheme" not in css
    assert len(re.findall(r':root\[data-theme="dark"\]', css)) >= 3
    source = source_js()
    theme = corps_de(source, "function appliquerTheme(")
    assert "dataset.theme" in theme and "colorScheme" in theme
    assert 'matchMedia("(prefers-color-scheme: dark)")' in source and 'addEventListener("change"' in source


def test_settings_are_reached_from_the_account_menu_only():
    """Step 12.2 (owner's remark): the ⚙️ button at the top left duplicated "Settings" in the account menu (the doctor's
    name): removed."""
    source = source_js()
    assert "boutonReglages" not in source and "reglages-btn" not in source
    assert "reglages-btn" not in (STATIC / "style.css").read_text(encoding="utf-8")
    assert '"#/reglages"' in corps_de(source, "function compteMenu(")
    assert 'kind === "reglages"' in corps_de(source, "async function route(")


def test_settings_page_gathers_appearance_security_and_language():
    source = source_js()
    reglages = corps_de(source, "async function viewReglages(")
    for attendu in ("panneauApparence(", "panneauLangue(", "panneau2FA(", "passwordPanel("):
        assert attendu in reglages, attendu
    apparence = corps_de(source, "function panneauApparence(")
    assert all(t in apparence for t in ('"auto"', '"clair"', '"sombre"', "/auth/reglages"))
    assert "optionsLangues()" in corps_de(source, "function panneauLangue(")  # active since step 11.7 (test_langues)
    compte = corps_de(source, "async function viewSecurity(")
    # The line "Password…: Settings" in "My account" was removed in 17.7b (owner's choice).
    assert "passwordPanel(" not in compte and "2fa" not in compte


def test_account_theme_is_applied_after_login():
    source = source_js()
    assert "appliquerTheme(me.theme)" in corps_de(source, "function renderShell(")
