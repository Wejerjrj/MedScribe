"""Étape 17.9d : la page du patient (`/patient/<lien>`, static/patient.html, patient.js, patient.css).

La même page pour tous les liens (elle ne révèle rien, jamais mise en cache), aucun script en ligne, un script sans
insertion de HTML, sans stockage durable (le jeton ne vit que dans l'onglet), aux couleurs du cabinet. Le parcours réel
(lien → code → ת״ז → onglets → message → Jarvis → hébreu) est piloté par `python -m tools.apercu_espace`."""

import re
from pathlib import Path

import esprima
import pytest

from app import couleurs

pytestmark = pytest.mark.usefixtures("facteurs")

STATIC = Path(__file__).parent.parent / "app" / "static"
JS = (STATIC / "patient.js").read_text(encoding="utf-8")
CSS = (STATIC / "patient.css").read_text(encoding="utf-8") + (STATIC / "document.css").read_text(encoding="utf-8")


def test_the_page_is_the_same_for_every_link_and_never_cached(client, invite):
    _, lien = invite
    a, b = client.get(f"/patient/{lien}"), client.get("/patient/" + "z" * 16)
    assert a.status_code == b.status_code == 200 and a.text == b.text
    assert a.headers["cache-control"] == "no-store" and "text/html" in a.headers["content-type"]
    assert '<script src="/static/patient.js"' in a.text and "<script>" not in a.text and "onclick=" not in a.text
    assert 'name="robots" content="noindex' in a.text and 'name="referrer" content="no-referrer"' in a.text


def test_the_page_runs_under_the_strict_content_security_policy(client, invite):
    _, lien = invite
    politique = client.get(f"/patient/{lien}").headers["content-security-policy"]
    assert "default-src 'self'" in politique and "unsafe-inline" not in politique and "unsafe-eval" not in politique


def test_the_script_is_valid_and_safe():
    esprima.parseScript(re.sub(r"catch\s*\{", "catch (_e) {", JS))
    for dangereux in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                      "localStorage", "indexedDB", "document.cookie", "setAttribute(\"style\""):
        assert dangereux not in JS, dangereux


def test_the_token_lives_in_the_tab_only_and_every_call_skips_the_cache():
    assert "sessionStorage" in JS and "cache: \"no-store\"" in JS
    for debut in (m.start() for m in re.finditer(r"fetch\(", JS)):
        appel = JS[debut:debut + 260]
        assert "no-store" in appel or "/static/langues/" in appel, appel


def test_the_page_never_puts_the_token_or_the_identity_number_in_an_address():
    assert "?token" not in JS and "&token" not in JS and "location.hash" not in JS and "history.pushState" not in JS
    assert "Authorization" in JS and "numero_identite" in JS and "?numero" not in JS


def test_the_session_closes_after_ten_idle_minutes_and_on_401():
    assert "INACTIVITE_MS = 10 * 60 * 1000" in JS and "fermerSession(true)" in JS and "status === 401" in JS


def test_every_css_variable_used_is_defined():
    definies = set(re.findall(r"(--[\w-]+)\s*:", CSS))
    utilisees = set(re.findall(r"var\((--[\w-]+)", CSS))
    assert not utilisees - definies, utilisees - definies


def test_the_layout_works_on_the_right_to_left_languages():
    assert "margin-left" not in CSS.split("Espace patient")[1] and "padding-left" not in CSS.split("Espace patient")[1]
    assert 'h("bdi"' in JS and 'dir: "auto"' in JS  # un numéro ou un texte latin garde son sens dans une page en hébreu
    assert 'DROITE_A_GAUCHE = ["he", "ar"]' in JS and "documentElement.dir" in JS


def test_the_public_state_carries_the_cabinet_colours_when_the_doctor_chose_some(client, auth, invite):
    _, lien = invite
    assert client.get(f"/api/public/patient/{lien}").json()["couleurs"] is None
    assert client.put("/api/auth/reglages", json={"couleur": 140}, headers=auth).status_code == 200
    c = client.get(f"/api/public/patient/{lien}").json()["couleurs"]
    palette = couleurs.palette(140)
    assert c["clair"] == {"accent": palette["clair"]["accent"], "accent-texte": palette["clair"]["accent-ink"]}
    assert set(c) == {"clair", "sombre"}


def test_a_closed_link_still_shows_the_page_but_says_nothing_about_the_patient(client, auth, invite):
    pid, lien = invite
    client.post(f"/api/patients/{pid}/espace/revoquer", headers=auth)
    r = client.get(f"/api/public/patient/{lien}")
    assert r.json()["etat"] == "revoque" and r.json()["canaux"] == []
    assert "Dupont" not in r.text and "Jean" not in r.text


def test_the_dossier_gives_the_cabinet_time_zone_for_appointments(client, auth, session):
    r = client.get("/api/patient/dossier", headers={"Authorization": f"Bearer {session}"})
    assert r.json()["medecin"]["fuseau"] == "Asia/Jerusalem" and "timeZone: fuseau()" in JS


def test_the_home_page_never_appends_a_null_panel():
    """Vu par l'aperçu le 29/10 : `main.append(null)` écrit « null » dans la page ; le panneau des messages de patients est
    absent quand il n'y en a pas."""
    from tests.interface import source_js

    source = source_js()
    assert "...[panneauDemandesAccueil(demandes)].filter(Boolean)" in source
    assert "if (!demandes.length) return null;" in source
