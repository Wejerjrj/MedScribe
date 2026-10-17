"""Signature du médecin (étape 12.7) : dessinée à l'écran ou prise en photo sur une feuille blanche.

Le fichier envoyé n'est jamais conservé : il est décodé (mêmes contrôles que la photo, app/photos.py), le fond est
retiré (papier, ombre de la main ou du téléphone), seule l'encre reste, recadrée au plus juste, en PNG transparent
d'une seule couleur d'encre. Elle est ensuite chiffrée en base (`doctors.signature`) et apposée sur les PDF du
médecin (app/pdf.py), jamais sur le consentement du patient.
"""

from io import BytesIO

from PIL import Image, ImageChops, ImageFilter

from app.photos import ouvrir

TRAVAIL = 1200  # côté le plus long pendant le nettoyage (px) : assez fin pour un trait de stylo photographié
LARGEUR_MAX, HAUTEUR_MAX = 900, 300  # sortie : ~6 cm imprimés à 380 ppp, quelques dizaines de Ko
ENCRE = (20, 33, 61)  # bleu nuit, comme un stylo
# Écart avec le papier autour (0 à 255) : en dessous, grain du papier ou bruit de la photo ; au-dessus, encre pleine.
ECART_MIN, ECART_PLEIN = 28, 80
ENCRE_MIN = 0.001  # part de l'image : en dessous, rien n'a été signé
ENCRE_MAX = 0.30  # au-delà, ce n'est pas une signature sur une feuille blanche (fond impossible à retirer)
BORD_IGNORE = 0.003  # part de l'encre ignorée sur chaque bord au recadrage : une poussière ne l'élargit pas
MARGE = 0.04


class SignatureInvalide(ValueError):
    """Image lisible mais sans signature exploitable ; `args[0]` est la clé du message (« serveur.signature_vide »)."""


def _papier(gris: Image.Image) -> Image.Image:
    """Couleur du papier en chaque point : l'encre (fine et sombre) disparaît quand on garde le plus clair des
    environs, puis on lisse. Suit l'éclairage inégal d'une photo (ombre d'un côté)."""
    petit = gris.resize((max(1, gris.width // 8), max(1, gris.height // 8)), Image.BOX)
    petit = petit.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2))
    return petit.resize(gris.size, Image.BILINEAR)


def _bornes(profil: list[float]) -> tuple[int, int]:
    """Premier et dernier indice qui comptent, en ignorant BORD_IGNORE de l'encre à chaque extrémité."""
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
    """PNG transparent : l'encre seule, recadrée, au plus LARGEUR_MAX x HAUTEUR_MAX. Lève PhotoInvalide (fichier
    refusé) ou SignatureInvalide (rien de signé, ou pas une signature sur une feuille blanche)."""
    img = ouvrir(contenu).convert("RGBA")
    feuille = Image.new("RGBA", img.size, "white")  # dessin à l'écran : la transparence devient du papier blanc
    feuille.alpha_composite(img)
    gris = feuille.convert("L")
    gris.thumbnail((TRAVAIL, TRAVAIL))
    ecart = ImageChops.subtract(_papier(gris), gris)  # 0 sur le papier, grand sur l'encre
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
