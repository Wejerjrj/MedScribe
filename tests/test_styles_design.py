"""Étape 12.12 : trois styles à comparer (remarque R11 du propriétaire : « le design devient ennuyant »).

Chaque style est une feuille posée PAR-DESSUS `app/static/style.css` (`docs/design/styles/<nom>.css`) : elle ne garde
que ce qui change. Le propriétaire les regarde sur des captures du cabinet de démo (`python -m tools.styles_design`)
puis en choisit un, appliqué à tout le site à l'étape 12.12b. Ces tests vérifient qu'aucun des trois n'est illisible
(contrastes WCAG AA, en clair ET en sombre) ni ne casse une règle du site (côtés début / fin pour l'hébreu et l'arabe,
mode sombre posé seulement par data-theme, variables connues, animations coupées sur demande).
"""

import re
from pathlib import Path

import pytest

from tests.test_langues import PROPRIETES_PHYSIQUES
from tools import styles_design

RACINE = Path(__file__).parent.parent
BASE = (RACINE / "app" / "static" / "style.css").read_text(encoding="utf-8")
DOSSIER = RACINE / "docs" / "design" / "styles"
NOMS = ["lumiere", "indigo", "sauge"]
CLAIR, SOMBRE = ":root", ':root[data-theme="dark"]'
# (texte, fond) : ce qui s'écrit sur quoi dans l'interface. 4,5:1 = minimum WCAG AA pour un texte de taille normale.
PAIRES = [("--ink", "--bg"), ("--ink", "--paper"), ("--muted", "--paper"), ("--muted", "--bg"),
          ("--accent", "--paper"), ("--accent-ink", "--accent"), ("--danger", "--paper"), ("--ok", "--paper"),
          ("--warn-ink", "--warn-bg"), ("--alert-ink", "--alert-bg"), ("--nav-ink", "--nav-bg"),
          ("--nav-muted", "--nav-bg"), ("--chat-head-ink", "--chat-head"), ("--chat-user-ink", "--chat-user")]


def _sans_commentaires(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _jetons(css: str, selecteur: str) -> dict[str, str]:
    """Variables déclarées dans les règles dont le sélecteur est exactement `selecteur`."""
    trouve = {}
    for sel, corps in re.findall(r"([^{}]+)\{([^{}]*)\}", _sans_commentaires(css)):
        if sel.strip() == selecteur:
            trouve.update((k, v.strip()) for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+)", corps))
    return trouve


def _theme(style: str, sombre: bool) -> dict[str, str]:
    """Valeurs vues par le navigateur. Ordre de la cascade : `:root[data-theme="dark"]` l'emporte sur `:root` quel
    que soit le fichier (sélecteur plus précis), puis le fichier du style l'emporte sur style.css."""
    jetons = {**_jetons(BASE, CLAIR), **_jetons(style, CLAIR)}
    if sombre:
        jetons.update({**_jetons(BASE, SOMBRE), **_jetons(style, SOMBRE)})
    return jetons


def _luminance(couleur: str) -> float:
    h = couleur.lstrip("#")
    h = "".join(c * 2 for c in h) if len(h) == 3 else h
    canaux = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canaux]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a: str, b: str) -> float:
    clair, fonce = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (clair + 0.05) / (fonce + 0.05)


def _style(nom: str) -> str:
    return (DOSSIER / f"{nom}.css").read_text(encoding="utf-8")


def test_contrast_helper_matches_the_wcag_reference():
    assert contraste("#000000", "#ffffff") == pytest.approx(21)
    assert contraste("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)  # gris connu : juste sous le minimum
    assert contraste("#fff", "#ffffff") == pytest.approx(1)


def test_the_tool_offers_the_current_style_and_three_new_ones():
    assert [s.nom for s in styles_design.STYLES] == ["actuel", *NOMS]
    assert all(s.titre and s.idee for s in styles_design.STYLES)
    assert len({s.titre for s in styles_design.STYLES}) == 4


@pytest.mark.parametrize("nom", NOMS)
@pytest.mark.parametrize("sombre", [False, True], ids=["clair", "sombre"])
def test_every_text_is_readable(nom, sombre):
    jetons = _theme(_style(nom), sombre)
    paires = PAIRES + [("--av-ink", f"--av-{i}") for i in range(1, 6)]
    paires += [(t, t.removesuffix("-ink")) for t in jetons if t.endswith("-ink") and t.removesuffix("-ink") in jetons]
    for texte, fond in paires:
        a, b = jetons[texte], jetons[fond]
        assert re.fullmatch(r"#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?", a) and re.fullmatch(r"#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?", b), \
            f"{texte} / {fond} : couleurs pleines attendues (un dégradé va dans une autre variable)"
        assert contraste(a, b) >= 4.5, f"{nom} {'sombre' if sombre else 'clair'} : {texte} {a} sur {fond} {b} " \
                                       f"= {contraste(a, b):.2f}:1"


@pytest.mark.parametrize("nom", NOMS)
def test_dark_mode_redefines_every_colour_the_style_changes(nom):
    """Sinon, en mode sombre, la couleur claire du style resterait (fond blanc dans un site sombre) ou l'ancienne
    couleur sombre de style.css reviendrait au milieu du nouveau style."""
    css = _style(nom)
    clair, sombre = _jetons(css, CLAIR), _jetons(css, SOMBRE)
    couleurs = {k for k, v in clair.items() if re.search(r"#[0-9a-fA-F]{3}|rgba?\(|gradient", v)}
    assert couleurs <= set(sombre), sorted(couleurs - set(sombre))


@pytest.mark.parametrize("nom", NOMS)
def test_style_follows_the_site_rules(nom):
    css = _style(nom)
    assert "prefers-color-scheme" not in css  # le mode sombre ne vient que de data-theme (étape 11.6)
    for regle in re.findall(r"[^{}]+\{[^{}]*\}", _sans_commentaires(css)):
        if '[dir="rtl"]' not in regle.split("{")[0]:
            assert not PROPRIETES_PHYSIQUES.search(regle), regle.strip()  # hébreu et arabe : début / fin seulement
    # Mouvement : coupé quand l'appareil le demande (réglage d'accessibilité).
    if re.search(r"animation|transition", css):
        assert "@media (prefers-reduced-motion: reduce)" in css


@pytest.mark.parametrize("nom", NOMS)
def test_style_uses_only_known_variables(nom):
    css = _style(nom)
    connues = set(re.findall(r"(--[\w-]+)\s*:", _sans_commentaires(BASE + css)))
    utilisees = set(re.findall(r"var\((--[\w-]+)", _sans_commentaires(css)))
    assert utilisees <= connues, sorted(utilisees - connues)
    nouvelles = set(re.findall(r"(--[\w-]+)\s*:", _sans_commentaires(css))) - set(re.findall(r"(--[\w-]+)\s*:", BASE))
    assert nouvelles <= utilisees | {"--bandeau"}, sorted(nouvelles - utilisees)  # aucune variable inutile


def test_style_sheet_is_laid_over_the_site_sheet():
    assert styles_design.feuille("actuel") == BASE
    lumiere = styles_design.feuille("lumiere")
    assert lumiere.startswith(BASE) and lumiere.endswith(_style("lumiere"))


def test_comparison_page_shows_every_screen_of_every_style():
    page = styles_design.page_comparaison()
    for style in styles_design.STYLES:
        assert style.titre in page and style.idee in page
        for ecran in styles_design.ECRANS:
            assert f'src="captures/{style.nom}_{ecran.nom}.png"' in page
    assert "<script" not in page  # page statique, ouverte d'un double-clic
