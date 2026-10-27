"""Icônes de l'application installée (étape 18.7a) : le « M » blanc du logo sur le dégradé du site (couleurs de la
teinte par défaut), dans les tailles qu'attendent l'iPhone (180, carré plein : iOS arrondit lui-même), Android et
l'ordinateur (192 et 512 arrondis) et l'icône « maskable » d'Android (512, carré plein, « M » dans la zone sûre).

    python -m tools.icones     → app/static/icones/*.png (gratuit, quelques secondes)
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app import couleurs

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "app" / "static" / "icones"
POLICE = RACINE / "app" / "polices" / "DejaVuSans-Bold.ttf"
SUR = 4  # dessin 4 fois plus grand puis réduit : bords lisses


def _rgb(hexa: str) -> tuple[int, int, int]:
    return tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5))


def icone(taille: int, arrondi: bool, lettre: float) -> Image.Image:
    """`lettre` : hauteur du « M » par rapport à l'icône."""
    palette = couleurs.palette(couleurs.DEFAUT)["clair"]
    a, b = _rgb(palette["accent"]), _rgb(palette["accent-2"])
    n = taille * SUR
    # Dégradé à 135° (haut gauche → bas droite), comme `--accent-fond`.
    xy = np.arange(n)
    t = Image.fromarray(((xy[:, None] + xy[None, :]) * 255 // (2 * n - 2)).astype(np.uint8), "L")
    fond = Image.composite(Image.new("RGB", (n, n), b), Image.new("RGB", (n, n), a), t)
    image = fond.convert("RGBA")
    if arrondi:
        masque = Image.new("L", (n, n), 0)
        ImageDraw.Draw(masque).rounded_rectangle((0, 0, n - 1, n - 1), radius=int(n * 0.22), fill=255)
        image.putalpha(masque)
    dessin = ImageDraw.Draw(image)
    police = ImageFont.truetype(str(POLICE), int(n * lettre))
    x0, y0, x1, y1 = dessin.textbbox((0, 0), "M", font=police)
    dessin.text(((n - (x1 - x0)) / 2 - x0, (n - (y1 - y0)) / 2 - y0), "M", font=police, fill=(255, 255, 255, 255))
    return image.resize((taille, taille), Image.LANCZOS)


ICONES = {
    "icone-180.png": (180, False, 0.52),  # iPhone (apple-touch-icon) : pas de transparence, iOS arrondit
    "icone-192.png": (192, True, 0.52),
    "icone-512.png": (512, True, 0.52),
    "icone-maskable-512.png": (512, False, 0.40),  # Android découpe un cercle : « M » dans les 80 % du centre
}


def main() -> None:
    SORTIE.mkdir(exist_ok=True)
    for nom, (taille, arrondi, lettre) in ICONES.items():
        image = icone(taille, arrondi, lettre)
        (image if arrondi else image.convert("RGB")).save(SORTIE / nom, optimize=True)
        print(nom)


if __name__ == "__main__":
    main()
