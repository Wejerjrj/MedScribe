"""Step 12.12c: the doctor chooses the site's colour in the Settings (owner's request, 18/10: "a huge variety of colours,
a rainbow, well presented, not a list of 30 colours"). A rainbow bar with a slider; the whole site changes live; "Save"
keeps it on the account (all their devices)."""

import json
import re
from pathlib import Path

import pytest

from app import couleurs
from tests.conftest import make_doctor
from tests.interface import source_js
from tests.test_jarvis import journal
from tests.test_reglages import corps_de

STATIC = Path(__file__).parent.parent / "app" / "static"
JS = source_js()
CSS = (STATIC / "style.css").read_text(encoding="utf-8")


# ---------- Serveur ----------

def test_colour_is_the_original_one_by_default(client, auth):
    me = client.get("/api/auth/me", headers=auth).json()
    assert me["couleur"] is None and me["palette"] is None  # nothing to set: the colours of style.css (indigo)


def test_colour_is_saved_on_the_account_with_its_palette(client, auth):
    r = client.put("/api/auth/reglages", json={"couleur": 140}, headers=auth)
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers=auth).json()
    assert me["couleur"] == 140 and me["palette"] == couleurs.palette(140)
    assert me["theme"] == "auto"  # the other settings do not change
    assert "update_reglages" in [a["action"] for a in journal(client, auth)]


def test_colour_is_personal(client, auth):
    client.put("/api/auth/reglages", json={"couleur": 30}, headers=auth)
    autre = make_doctor(client, "autre@example.com")
    assert client.get("/api/auth/me", headers=autre).json()["couleur"] is None


@pytest.mark.parametrize("couleur", [360, -5, 12.5, "rouge", None])
def test_impossible_colour_is_refused(client, auth, couleur):
    assert client.put("/api/auth/reglages", json={"couleur": couleur}, headers=auth).status_code == 422
    assert client.get("/api/auth/me", headers=auth).json()["couleur"] is None


def test_back_to_the_original_colour(client, auth):
    client.put("/api/auth/reglages", json={"couleur": 200}, headers=auth)
    me = client.put("/api/auth/reglages", json={"couleur": couleurs.DEFAUT}, headers=auth).json()
    assert me["couleur"] == couleurs.DEFAUT and me["palette"] == couleurs.palette(couleurs.DEFAUT)


def test_rainbow_table_is_public_cached_and_complete(client):
    """The rainbow bar and the live preview: all hues in steps of 5°, without login (nothing personal), cached by the
    browser."""
    r = client.get("/api/couleurs")
    assert r.status_code == 200 and "max-age" in r.headers["cache-control"]
    table = r.json()
    assert table["pas"] == 5 and table["defaut"] == couleurs.DEFAUT
    assert [p["teinte"] for p in table["palettes"]] == list(range(0, 360, 5))
    for p in table["palettes"][::9]:
        assert {"clair": p["clair"], "sombre": p["sombre"]} == couleurs.palette(p["teinte"])
    assert couleurs.DEFAUT % 5 == 0  # the original colour is on the bar
    # The bar shows the most vivid version of each hue (a real rainbow); the site takes colours dark enough to be read.
    vives = [p["vive"] for p in table["palettes"]]
    assert len(set(vives)) == 72 and all(re.fullmatch(r"#[0-9a-f]{6}", v) for v in vives)
    assert vives[0] != table["palettes"][0]["clair"]["accent"]


# ---------- Interface ----------

def test_settings_page_has_the_rainbow_panel():
    assert "panneauCouleur()" in corps_de(JS, "async function viewReglages(")
    panneau = corps_de(JS, "function panneauCouleur(")
    assert 'type: "range"' in panneau and "step: 5" in panneau and 'class: "arc-en-ciel"' in panneau
    assert 'api("/couleurs")' in panneau
    for cle in ("couleur.titre", "couleur.origine"):
        assert f'tr("{cle}")' in panneau
    assert "oninput" in panneau and "setTimeout(enregistrer" in panneau  # en direct, puis retenue seule (20.1)
    assert '"aria-valuetext"' in panneau  # the colour's name is read by the screen reader


def test_colour_names_are_written_out_for_the_translations():
    """Nine names ("Indigo", "Turquoise"...) shown under the bar: written in full (language test)."""
    noms = corps_de(JS, "function nomCouleur(")
    for nom in ("rouge", "orange", "jaune", "vert", "turquoise", "bleu", "indigo", "violet", "rose"):
        assert f'tr("couleur.{nom}")' in noms


def test_colours_follow_the_theme_and_survive_a_reload():
    assert "poserCouleurs()" in corps_de(JS, "function appliquerTheme(")  # light / dark: the other half of the palette
    assert "appliquerCouleurs(me.palette)" in corps_de(JS, "function renderShell(")  # right at login
    # Leaving the Settings without saving: the saved colour comes back.
    assert "appliquerCouleurs(me.palette)" in corps_de(JS, "async function route(")
    # Copy on the device (no indigo flash when loading), read back with suspicion: only "#rrggbb".
    assert JS.index('localStorage.getItem("ms_couleurs")') < JS.index('appliquerTheme(localStorage.getItem("ms_theme"))')
    lecture = corps_de(JS, "function couleursEnregistrees(")
    assert "#[0-9a-f]{6}" in lecture


def test_rainbow_bar_is_never_mirrored():
    """In Hebrew and Arabic the page flips, but a colour spectrum has no reading direction."""
    assert '[dir="rtl"] .arc-en-ciel { direction: ltr; }' in CSS
    assert re.search(r"\.arc-en-ciel::-webkit-slider-thumb", CSS) and re.search(r"\.arc-en-ciel::-moz-range-thumb", CSS)


def test_every_language_has_the_colour_texts():
    for code in ("fr", "en", "he", "ar", "ru", "es"):
        textes = json.loads((STATIC / "langues" / f"{code}.json").read_text(encoding="utf-8"))
        assert "{nom}" in textes["couleur.nom"]
        assert all(textes[f"couleur.{n}"] for n in ("rouge", "turquoise", "indigo", "rose"))
