"""Colours of the site, all derived from a single hue (steps 12.12b-c).

The owner's choice (18/10/2026): the "Indigo" style for the whole site, and each doctor picks the colour from a rainbow. One
hue (0 to 359°, the colour wheel) gives every colour that depends on it, in light AND dark mode. They are computed in the
OKLCH space, where lightness is the one the eye perceives (a yellow and a blue of the same lightness look equally light
there), then:
  - brought back into the colours a screen can show (sRGB) by lowering the saturation, without clipping (which would change
    the lightness and the hue);
  - darkened or lightened step by step until they are readable on their backgrounds (WCAG AA contrast ≥ 4.5:1).
`tests/test_couleurs.py` checks it for all 360 hues. Colours that do not depend on the hue (red for errors, green for
success, warnings, avatars) stay fixed in `style.css`.
"""

import math
from functools import cache

DEFAUT = 275  # indigo: the site's colour as long as the doctor has not picked another one
# "Archives" space (step 12.13, the owner's remark R4: "a light brown colour, an archive feel"): a low-saturation orange hue,
# that is, brown; the same palette for every doctor.
ARCHIVES = 55
SATURATION_ARCHIVES = 0.5
PAS = 5  # step of the rainbow bar of the Settings (72 hues); DEFAUT must be a multiple of it
MINIMUM = 4.6  # a little above 4.5:1: a margin for the rounding of colours on screen
# Patient avatars (fixed: six soft colours that can be told apart at a glance, initials readable on them)
AVATARS = {"clair": ["#e3defe", "#ffdcef", "#d5ecff", "#dff5e4", "#fde8cf", "#f9f1c4"],
           "sombre": ["#342c6e", "#5a2a4c", "#1f3d5e", "#23473a", "#5a4020", "#4d4718"]}
AVATAR_ENCRE = {"clair": "#231d4a", "sombre": "#f3f1ff"}


def _lineaire(clarte: float, chroma: float, teinte: float) -> tuple[float, float, float]:
    """OKLCH → linear sRGB (formulas by Björn Ottosson, the author of OKLab)."""
    a, b = chroma * math.cos(math.radians(teinte)), chroma * math.sin(math.radians(teinte))
    l_ = (clarte + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (clarte - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (clarte - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _affichable(rgb: tuple[float, float, float]) -> bool:
    return all(-1e-7 <= c <= 1 + 1e-7 for c in rgb)


def _couleur(clarte: float, chroma: float, teinte: float) -> str:
    """Hexadecimal colour; saturation lowered (binary search) if the screen cannot show it."""
    if not _affichable(_lineaire(clarte, chroma, teinte)):
        chroma = min(chroma, _chroma_max(clarte, teinte))

    def canal(c: float) -> int:
        c = min(max(c, 0.0), 1.0)
        return round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))

    return "#" + "".join(f"{canal(c):02x}" for c in _lineaire(clarte, chroma, teinte))


def _luminance(couleur: str) -> float:
    canaux = [int(couleur[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canaux]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a: str, b: str) -> float:
    """Rapport de contraste WCAG entre deux couleurs « #rrggbb » (1 = identiques, 21 = noir sur blanc)."""
    clair, fonce = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (clair + 0.05) / (fonce + 0.05)


def _lisible(clarte: float, chroma: float, teinte: float, fonds: list[str], sens: int) -> str:
    """Starting colour, darkened (direction -1) or lightened (+1) until it reads on each of the backgrounds."""
    while 0 <= clarte <= 1:
        couleur = _couleur(clarte, chroma, teinte)
        if all(contraste(couleur, fond) >= MINIMUM for fond in fonds):
            return couleur
        clarte += sens * 0.01
    raise ValueError(f"aucune couleur lisible pour la teinte {teinte}")


def _clair(t: float, s: float = 1.0) -> dict[str, str]:
    t2, tj = (t + 25) % 360, (t + 50) % 360  # end of the buttons' gradient, end of Jarvis's gradient
    p = {"bg": _couleur(.975, .012 * s, t), "paper": "#ffffff", "chat-bg": _couleur(.985, .008 * s, t),
         "line": _couleur(.91, .025 * s, t), "accent-doux": _couleur(.95, .035 * s, t), "trait": _couleur(.84, .08 * s, t),
         "accent-ink": "#ffffff", "nav-haut": _couleur(.31, .13 * s, t), "nav-bas": _couleur(.22, .09 * s, t),
         "nav-bg": _couleur(.26, .11 * s, t), "nav-active": _couleur(.38, .12 * s, t),
         "jarvis-1": _couleur(.58, .2 * s, t), "jarvis-2": _couleur(.58, .2 * s, tj)}
    fonds = [p["bg"], p["paper"], p["accent-doux"], p["chat-bg"]]
    p["ink"] = _lisible(.24, .04 * s, t, fonds, -1)
    p["muted"] = _lisible(.50, .035 * s, t, fonds, -1)
    p["accent"] = _lisible(.52, .20 * s, t, fonds, -1)
    p["accent-2"] = _lisible(.52, .20 * s, t2, [p["accent-ink"]], -1)
    menu = [p["nav-haut"], p["nav-bas"], p["nav-bg"], p["nav-active"]]
    p["nav-ink"] = _lisible(.97, .015 * s, t, menu, +1)
    p["nav-muted"] = _lisible(.80, .04 * s, t, menu[:3], +1)
    p["jarvis-tete-2"] = _lisible(.36, .13 * s, tj, [p["nav-ink"]], -1)
    p.update({"chat-head": p["nav-haut"], "chat-head-ink": p["nav-ink"], "chat-user": p["accent"],
              "chat-user-ink": p["accent-ink"]})
    return p


def _sombre(t: float, s: float = 1.0) -> dict[str, str]:
    t2, tj = (t + 25) % 360, (t + 50) % 360
    p = {"bg": _couleur(.17, .03 * s, t), "paper": _couleur(.21, .035 * s, t), "chat-bg": _couleur(.19, .03 * s, t),
         "line": _couleur(.32, .04 * s, t), "accent-doux": _couleur(.29, .06 * s, t), "trait": _couleur(.43, .10 * s, t),
         "nav-haut": _couleur(.20, .06 * s, t), "nav-bas": _couleur(.13, .04 * s, t), "nav-bg": _couleur(.16, .05 * s, t),
         "nav-active": _couleur(.27, .07 * s, t), "jarvis-1": _couleur(.55, .2 * s, t),
         "jarvis-2": _couleur(.55, .2 * s, tj)}
    fonds = [p["bg"], p["paper"], p["accent-doux"], p["chat-bg"]]
    p["ink"] = _lisible(.94, .015 * s, t, fonds, +1)
    p["muted"] = _lisible(.75, .03 * s, t, fonds, +1)
    p["accent"] = _lisible(.76, .14 * s, t, fonds, +1)
    p["accent-2"] = _couleur(.76, .14 * s, t2)
    p["accent-ink"] = _lisible(.22, .08 * s, t, [p["accent"], p["accent-2"]], -1)
    menu = [p["nav-haut"], p["nav-bas"], p["nav-bg"], p["nav-active"]]
    p["nav-ink"] = _lisible(.94, .015 * s, t, menu, +1)
    p["nav-muted"] = _lisible(.74, .03 * s, t, menu[:3], +1)
    p["jarvis-tete-2"] = _lisible(.30, .10 * s, tj, [p["nav-ink"]], -1)
    p.update({"chat-head": p["nav-haut"], "chat-head-ink": p["nav-ink"], "chat-user": p["accent"],
              "chat-user-ink": p["accent-ink"]})
    return p


@cache
def vive(teinte: int) -> str:
    """The most vivid version of a hue (the lightness at which the screen shows it most saturated): the rainbow bar of the
    Settings. Never for text: a bright yellow does not read on white."""
    clarte = max((c / 100 for c in range(40, 96)), key=lambda c: _chroma_max(c, teinte))
    return _couleur(clarte, 0.4, teinte)


def _chroma_max(clarte: float, teinte: float) -> float:
    """Strongest saturation the screen can show for this lightness and this hue (binary search)."""
    bas, haut = 0.0, 0.4
    for _ in range(24):
        milieu = (bas + haut) / 2
        bas, haut = (milieu, haut) if _affichable(_lineaire(clarte, milieu, teinte)) else (bas, milieu)
    return bas


@cache
def _palette(teinte: int) -> dict[str, dict[str, str]]:
    return {"clair": _clair(teinte), "sombre": _sombre(teinte)}


def palette(teinte: int) -> dict[str, dict[str, str]]:
    """Colours of the site for a hue in degrees (read modulo 360): {"clair": {variable: "#rrggbb"}, "sombre": ...}. The
    names are those of the CSS variables of style.css, without "--"."""
    if not isinstance(teinte, int) or isinstance(teinte, bool):
        raise TypeError("teinte : un nombre entier de degrés")
    resultat = _palette(teinte % 360)
    return {theme: dict(couleurs) for theme, couleurs in resultat.items()}  # copie : le cache reste intact


@cache
def _palette_archives() -> dict[str, dict[str, str]]:
    return {"clair": _clair(ARCHIVES, SATURATION_ARCHIVES), "sombre": _sombre(ARCHIVES, SATURATION_ARCHIVES)}


def palette_archives() -> dict[str, dict[str, str]]:
    """Colours of the "Archives" space (step 12.13): light brown, the same variables and the same contrasts as `palette`."""
    return {theme: dict(couleurs) for theme, couleurs in _palette_archives().items()}
