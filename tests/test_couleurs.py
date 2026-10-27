"""Étapes 12.12b-c : couleurs du site tirées d'une seule teinte (choix du propriétaire : base Indigo, et le médecin
choisit sa couleur dans un arc-en-ciel). Quelle que soit la teinte, en clair comme en sombre, chaque texte doit rester
lisible (contraste WCAG AA ≥ 4,5:1) ; les couleurs par défaut de style.css sont celles de `couleurs.palette(DEFAUT)`."""

import re
from pathlib import Path

import pytest

from app import couleurs
from app.couleurs import contraste
from tests.interface import source_js

STATIC = Path(__file__).parent.parent / "app" / "static"
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
JS = source_js()
CLAIR, SOMBRE = ":root", ':root[data-theme="dark"]'
# (texte, fond) : ce qui s'écrit sur quoi dans l'interface.
PAIRES = [("ink", "bg"), ("ink", "paper"), ("ink", "accent-doux"), ("muted", "paper"), ("muted", "bg"),
          ("muted", "accent-doux"), ("accent", "paper"), ("accent", "bg"), ("accent", "accent-doux"),
          ("accent-ink", "accent"), ("accent-ink", "accent-2"), ("danger", "paper"), ("ok", "paper"),
          ("warn-ink", "warn-bg"), ("alert-ink", "alert-bg"), ("nav-ink", "nav-bg"), ("nav-ink", "nav-haut"),
          ("nav-ink", "nav-bas"), ("nav-ink", "nav-active"), ("nav-muted", "nav-bg"), ("nav-muted", "nav-haut"),
          ("nav-muted", "nav-bas"), ("chat-head-ink", "chat-head"), ("chat-head-ink", "jarvis-tete-2"),
          ("chat-user-ink", "chat-user"), ("chat-user-ink", "accent-2"), ("ink", "chat-bg")]
HEX = re.compile(r"#[0-9a-f]{6}")


def _jetons(selecteur: str) -> dict[str, str]:
    trouve = {}
    for sel, corps in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", CSS, flags=re.DOTALL)):
        if sel.strip() == selecteur:
            trouve.update((k, v.strip()) for k, v in re.findall(r"--([\w-]+)\s*:\s*([^;]+)", corps))
    return trouve


FIXES = {"clair": _jetons(CLAIR), "sombre": {**_jetons(CLAIR), **_jetons(SOMBRE)}}  # rouge, vert, alertes


def test_contrast_matches_the_wcag_reference():
    assert contraste("#000000", "#ffffff") == pytest.approx(21)
    assert contraste("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)  # gris connu : juste sous le minimum
    assert contraste("#ffffff", "#ffffff") == pytest.approx(1)


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_every_hue_of_the_rainbow_is_readable(theme):
    for teinte in range(360):
        jetons = {**FIXES[theme], **couleurs.palette(teinte)[theme]}
        for texte, fond in PAIRES:
            assert HEX.fullmatch(jetons[texte]) and HEX.fullmatch(jetons[fond]), (teinte, texte, fond)
            assert contraste(jetons[texte], jetons[fond]) >= 4.5, \
                f"teinte {teinte} ({theme}) : {texte} {jetons[texte]} sur {fond} {jetons[fond]}"


def test_the_rainbow_really_changes_the_colours():
    """« Une énorme variété » : 72 teintes (pas de 5°) = 72 accents différents, vifs (pas grisâtres)."""
    accents = [couleurs.palette(t)["clair"]["accent"] for t in range(0, 360, 5)]
    assert len(set(accents)) == 72
    for teinte in (0, 30, 140, 230, 275, 320):  # rouge, orange, vert, bleu, indigo, rose
        r, g, b = (int(couleurs.palette(teinte)["clair"]["accent"][i:i + 2], 16) for i in (1, 3, 5))
        assert max(r, g, b) - min(r, g, b) > 70, teinte


def test_hue_is_read_modulo_360_and_rejects_nonsense():
    assert couleurs.palette(360) == couleurs.palette(0) and couleurs.palette(-85) == couleurs.palette(275)
    with pytest.raises(TypeError):
        couleurs.palette("indigo")


@pytest.mark.parametrize("theme, selecteur", [("clair", CLAIR), ("sombre", SOMBRE)])
def test_style_css_defaults_are_the_default_palette(theme, selecteur):
    """style.css s'affiche avant toute connexion (page de connexion) : mêmes couleurs que la palette indigo."""
    css = _jetons(selecteur)
    attendu = couleurs.palette(couleurs.DEFAUT)[theme]
    assert {k: css.get(k) for k in attendu} == attendu
    for i, fond in enumerate(couleurs.AVATARS[theme]):
        assert css[f"av-{i}"] == fond
    assert css["av-ink"] == couleurs.AVATAR_ENCRE[theme]


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_avatar_colours_are_readable(theme):
    assert len(couleurs.AVATARS[theme]) == 6
    for fond in couleurs.AVATARS[theme]:
        assert contraste(couleurs.AVATAR_ENCRE[theme], fond) >= 4.5, fond


def test_gradients_are_built_from_the_palette():
    """Les dégradés (boutons, menu, Jarvis) se calculent dans le CSS à partir des couleurs de la palette : changer la
    teinte (12.12c) ne demande de poser que des couleurs pleines."""
    clair = _jetons(CLAIR)
    assert clair["accent-fond"] == "linear-gradient(135deg, var(--accent), var(--accent-2))"
    assert clair["nav-fond"] == "linear-gradient(180deg, var(--nav-haut), var(--nav-bas))"
    assert clair["jarvis-fond"] == "linear-gradient(135deg, var(--jarvis-1), var(--jarvis-2))"
    assert clair["jarvis-tete"] == "linear-gradient(120deg, var(--chat-head), var(--jarvis-tete-2))"
    assert "height: calc(100vh - var(--bandeau, 0px)); background: var(--nav-fond);" in CSS  # menu
    assert "z-index: 50; background: var(--nav-fond);" in CSS  # barre du téléphone
    assert "background: var(--nav-bg)" not in CSS


def test_avatar_colour_follows_the_patient_not_its_rank():
    """Même couleur pour un patient dans le menu, la frise du jour et sa fiche (tirée de son numéro, sinon du nom)."""
    assert "function classeAvatar(" in JS
    assert JS.count("classeAvatar(") >= 4  # définition + menu + frise + fiche
    for i in range(6):
        assert f".avatar.av-{i} {{ background: var(--av-{i}); color: var(--av-ink); }}" in CSS
    assert "nth-child(5n" not in CSS


def test_jarvis_button_keeps_room_on_wide_screens():
    """Vu sur les captures de 12.12 : sur 1440 × 900, le rond de Jarvis cachait « Ajouter » des tâches."""
    assert re.search(r"@media \(min-width: 761px\) \{\s*\.main \{ padding-inline-end: 96px; \}", CSS)


def test_no_comparison_leftovers():
    racine = Path(__file__).parent.parent
    assert not (racine / "tools" / "styles_design.py").exists()
    assert not (racine / "docs" / "design" / "styles").exists()
