"""Étape 12.12c : le médecin choisit la couleur du site dans les Réglages (demande du propriétaire, 18/10 : « une
énorme variété de couleurs, un arc-en-ciel, bien présenté, pas une liste de 30 couleurs »). Une barre arc-en-ciel avec
un curseur ; tout le site change en direct ; « Enregistrer » la retient sur le compte (tous ses appareils)."""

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
    assert me["couleur"] is None and me["palette"] is None  # rien à poser : les couleurs de style.css (indigo)


def test_colour_is_saved_on_the_account_with_its_palette(client, auth):
    r = client.put("/api/auth/reglages", json={"couleur": 140}, headers=auth)
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers=auth).json()
    assert me["couleur"] == 140 and me["palette"] == couleurs.palette(140)
    assert me["theme"] == "auto"  # les autres réglages ne changent pas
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
    """La barre arc-en-ciel et l'aperçu en direct : toutes les teintes par pas de 5°, sans connexion (rien de
    personnel), mises en cache par le navigateur."""
    r = client.get("/api/couleurs")
    assert r.status_code == 200 and "max-age" in r.headers["cache-control"]
    table = r.json()
    assert table["pas"] == 5 and table["defaut"] == couleurs.DEFAUT
    assert [p["teinte"] for p in table["palettes"]] == list(range(0, 360, 5))
    for p in table["palettes"][::9]:
        assert {"clair": p["clair"], "sombre": p["sombre"]} == couleurs.palette(p["teinte"])
    assert couleurs.DEFAUT % 5 == 0  # la couleur d'origine est sur la barre
    # La barre montre la version la plus éclatante de chaque teinte (un vrai arc-en-ciel) ; le site, lui, prend des
    # couleurs assez foncées pour être lues.
    vives = [p["vive"] for p in table["palettes"]]
    assert len(set(vives)) == 72 and all(re.fullmatch(r"#[0-9a-f]{6}", v) for v in vives)
    assert vives[0] != table["palettes"][0]["clair"]["accent"]


# ---------- Interface ----------

def test_settings_page_has_the_rainbow_panel():
    assert "panneauCouleur()" in corps_de(JS, "async function viewReglages(")
    panneau = corps_de(JS, "function panneauCouleur(")
    assert 'type: "range"' in panneau and "step: 5" in panneau and 'class: "arc-en-ciel"' in panneau
    assert 'api("/couleurs")' in panneau
    for cle in ("couleur.titre", "couleur.origine", "commun.enregistrer", "commun.annuler"):
        assert f'tr("{cle}")' in panneau
    assert "oninput" in panneau  # aperçu en direct, avant d'enregistrer
    assert '"aria-valuetext"' in panneau  # le nom de la couleur est lu au lecteur d'écran


def test_colour_names_are_written_out_for_the_translations():
    """Neuf noms (« Indigo », « Turquoise »...) affichés sous la barre : écrits en toutes lettres (test des langues)."""
    noms = corps_de(JS, "function nomCouleur(")
    for nom in ("rouge", "orange", "jaune", "vert", "turquoise", "bleu", "indigo", "violet", "rose"):
        assert f'tr("couleur.{nom}")' in noms


def test_colours_follow_the_theme_and_survive_a_reload():
    assert "poserCouleurs()" in corps_de(JS, "function appliquerTheme(")  # clair / sombre : l'autre moitié de la palette
    assert "appliquerCouleurs(me.palette)" in corps_de(JS, "function renderShell(")  # dès la connexion
    # Quitter les Réglages sans enregistrer : la couleur retenue revient.
    assert "appliquerCouleurs(me.palette)" in corps_de(JS, "async function route(")
    # Copie sur l'appareil (pas d'éclair indigo au chargement), relue avec méfiance : seulement des « #rrggbb ».
    assert JS.index('localStorage.getItem("ms_couleurs")') < JS.index('appliquerTheme(localStorage.getItem("ms_theme"))')
    lecture = corps_de(JS, "function couleursEnregistrees(")
    assert "#[0-9a-f]{6}" in lecture


def test_rainbow_bar_is_never_mirrored():
    """En hébreu et en arabe la page se retourne, mais un spectre de couleurs n'a pas de sens de lecture."""
    assert '[dir="rtl"] .arc-en-ciel { direction: ltr; }' in CSS
    assert re.search(r"\.arc-en-ciel::-webkit-slider-thumb", CSS) and re.search(r"\.arc-en-ciel::-moz-range-thumb", CSS)


def test_every_language_has_the_colour_texts():
    for code in ("fr", "en", "he", "ar", "ru", "es"):
        textes = json.loads((STATIC / "langues" / f"{code}.json").read_text(encoding="utf-8"))
        assert "{nom}" in textes["couleur.nom"]
        assert all(textes[f"couleur.{n}"] for n in ("rouge", "turquoise", "indigo", "rose"))
