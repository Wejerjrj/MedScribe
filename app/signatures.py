"""The doctor's signature (step 12.7): drawn on screen or photographed on a white sheet.

The uploaded file is never kept: it is decoded (same checks as the photo, app/photos.py), the background is removed (paper,
shadow of the hand or the phone), only the ink remains, cropped tightly, as a transparent PNG with a single ink colour. It is
then encrypted in the database (`doctors.signature`) and placed on the doctor's PDFs (app/pdf.py), never on the patient's
consent.
"""

from io import BytesIO

from PIL import Image, ImageChops, ImageFilter

from app.photos import ouvrir

TRAVAIL = 1200  # longest side during the cleaning (px): fine enough for a photographed pen stroke
LARGEUR_MAX, HAUTEUR_MAX = 900, 300  # output: ~6 cm printed at 380 ppi, a few tens of KB
ENCRE = (20, 33, 61)  # bleu nuit, comme un stylo
# Difference from the surrounding paper (0 to 255): below, paper grain or photo noise; above, solid ink.
ECART_MIN, ECART_PLEIN = 28, 80
ENCRE_MIN = 0.001  # share of the image: below this, nothing was signed
ENCRE_MAX = 0.30  # beyond this, it is not a signature on a white sheet (background impossible to remove)
BORD_IGNORE = 0.003  # share of the ink ignored on each edge when cropping: a speck of dust does not widen it
MARGE = 0.04


class SignatureInvalide(ValueError):
    """Readable image but without a usable signature; `args[0]` is the message key ("serveur.signature_vide")."""


def _papier(gris: Image.Image) -> Image.Image:
    """Colour of the paper at each point: the ink (thin and dark) disappears when the lightest of the surroundings is
    kept, then it is smoothed. Follows the uneven lighting of a photo (shadow on one side)."""
    petit = gris.resize((max(1, gris.width // 8), max(1, gris.height // 8)), Image.BOX)
    petit = petit.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2))
    return petit.resize(gris.size, Image.BILINEAR)


def _bornes(profil: list[float]) -> tuple[int, int]:
    """First and last index that count, ignoring BORD_IGNORE of the ink at each end."""
    total, cumul = sum(profil), 0.0
    debut = 0
    for i, v in enumerate(profil):
        cumul += v
        if cumul > total * BORD_IGNORE:
            debut = i
            break
    cumul, fin = 0.0, len(profil) - 1
    for i in range(len(profil) - 1, -1, -1):
        cumul += profil[i]
        if cumul > total * BORD_IGNORE:
            fin = i
            break
    return debut, fin + 1


def normaliser(contenu: bytes) -> bytes:
    """Transparent PNG: the ink alone, cropped, at most LARGEUR_MAX x HAUTEUR_MAX. Raises PhotoInvalide (file refused) or
    SignatureInvalide (nothing signed, or not a signature on a white sheet)."""
    img = ouvrir(contenu).convert("RGBA")
    feuille = Image.new("RGBA", img.size, "white")  # drawing on screen: transparency becomes white paper
    feuille.alpha_composite(img)
    gris = feuille.convert("L")
    gris.thumbnail((TRAVAIL, TRAVAIL))
    ecart = ImageChops.subtract(_papier(gris), gris)  # 0 on the paper, large on the ink
    alpha = ecart.point(lambda e: 0 if e < ECART_MIN else min(255, (e - ECART_MIN) * 255 // (ECART_PLEIN - ECART_MIN)))

    encre = alpha.point(lambda a: 255 if a > 128 else 0)
    part = encre.histogram()[255] / (encre.width * encre.height)
    if part < ENCRE_MIN:
        raise SignatureInvalide("serveur.signature_vide")
    if part > ENCRE_MAX:
        raise SignatureInvalide("serveur.signature_fond")

    # Recadrage : moyenne de chaque colonne / ligne (redimensionnement en une seule ligne / colonne).
    x0, x1 = _bornes(list(encre.resize((encre.width, 1), Image.BOX).get_flattened_data()))
    y0, y1 = _bornes(list(encre.resize((1, encre.height), Image.BOX).get_flattened_data()))
    marge = round(MARGE * max(x1 - x0, y1 - y0))
    boite = (max(0, x0 - marge), max(0, y0 - marge), min(alpha.width, x1 + marge), min(alpha.height, y1 + marge))

    sortie = Image.new("RGBA", alpha.size, ENCRE)
    sortie.putalpha(alpha)
    sortie = sortie.crop(boite)
    sortie.thumbnail((LARGEUR_MAX, HAUTEUR_MAX), Image.LANCZOS)
    buf = BytesIO()
    sortie.save(buf, "PNG", optimize=True)
    return buf.getvalue()
