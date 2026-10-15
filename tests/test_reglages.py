"""Étape 11.6 : page « Réglages » (icône ⚙️ en haut à gauche) : apparence (automatique / clair / sombre, retenue sur
le compte du médecin), sécurité (mot de passe, double authentification, déplacés de « Mon compte »), langue (active
à l'étape 11.7)."""

import json
import re
from pathlib import Path

import pytest

from tests.test_jarvis import journal

STATIC = Path(__file__).parent.parent / "app" / "static"


def corps_de(source: str, signature: str) -> str:
    debut = source.index(signature)
    return source[debut:source.index("\n}\n", debut)]


# ---------- Serveur : le thème est retenu sur le compte ----------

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
    """Le CSS ne lit plus le réglage de l'ordinateur directement : seulement data-theme, posé par app.js (qui suit
    l'appareil en mode automatique). Sinon « Clair » forcé resterait sombre sur un ordinateur en mode sombre."""
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "prefers-color-scheme" not in css
    assert len(re.findall(r':root\[data-theme="dark"\]', css)) >= 3
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    theme = corps_de(source, "function appliquerTheme(")
    assert "dataset.theme" in theme and "colorScheme" in theme
    assert 'matchMedia("(prefers-color-scheme: dark)")' in source and 'addEventListener("change"' in source


def test_settings_are_reached_from_the_account_menu_only():
    """Étape 12.2 (remarque du propriétaire) : le bouton ⚙️ en haut à gauche faisait doublon avec « Réglages » du menu du
    compte (nom du médecin) : retiré."""
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "boutonReglages" not in source and "reglages-btn" not in source
    assert "reglages-btn" not in (STATIC / "style.css").read_text(encoding="utf-8")
    assert '"#/reglages"' in corps_de(source, "function compteMenu(")
    assert 'kind === "reglages"' in corps_de(source, "async function route(")


def test_settings_page_gathers_appearance_security_and_language():
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    reglages = corps_de(source, "async function viewReglages(")
    for attendu in ("panneauApparence(", "panneauLangue(", "panneau2FA(", "passwordPanel("):
        assert attendu in reglages, attendu
    apparence = corps_de(source, "function panneauApparence(")
    assert all(t in apparence for t in ('"auto"', '"clair"', '"sombre"', "/auth/reglages"))
    assert "optionsLangues()" in corps_de(source, "function panneauLangue(")  # active depuis l'étape 11.7 (test_langues)
    compte = corps_de(source, "async function viewSecurity(")
    assert "passwordPanel(" not in compte and "2fa" not in compte and 'tr("compte.ailleurs")' in compte
    fr = json.loads((STATIC / "langues" / "fr.json").read_text(encoding="utf-8"))
    assert "Réglages" in fr["compte.ailleurs"]  # « Mon compte » dit où sont passés mot de passe et 2FA


def test_account_theme_is_applied_after_login():
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "appliquerTheme(me.theme)" in corps_de(source, "function renderShell(")
