"""Photo du médecin : le fichier envoyé n'est jamais conservé tel quel.

Il est décodé, recadré en carré et ré-encodé en JPEG : les métadonnées (position GPS de l'appareil photo, modèle...)
disparaissent et un fichier piégé ne survit pas au ré-encodage.
"""

import warnings
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

PHOTO_MAX_OCTETS = 5 * 1024 * 1024
PHOTO_COTE = 256  # pixels : assez pour l'affichage (pastille, page « Mon compte »), ~15 Ko en base
FORMATS = {"JPEG", "PNG", "WEBP"}
PIXELS_MAX = 40_000_000  # au-delà, une « bombe » (petit fichier, image gigantesque) saturerait la mémoire au décodage


class PhotoInvalide(ValueError):
    pass


def normaliser(contenu: bytes) -> bytes:
    """JPEG carré de PHOTO_COTE px, sans métadonnées. Lève PhotoInvalide si ce n'est pas une photo acceptable."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)  # alerte de Pillow = refus, pas un log
            img = Image.open(BytesIO(contenu))  # lecture de l'en-tête seulement : rien n'est encore décodé
        with img:
            if img.format not in FORMATS:
                raise PhotoInvalide("Format non pris en charge : JPEG, PNG ou WEBP.")
            if img.width * img.height > PIXELS_MAX:
                raise PhotoInvalide("Image trop grande.")
            img = ImageOps.exif_transpose(img)  # photo de téléphone : remise à l'endroit avant d'oublier l'EXIF
            carre = ImageOps.fit(img.convert("RGB"), (PHOTO_COTE, PHOTO_COTE))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise PhotoInvalide("Fichier illisible : envoyez une photo JPEG, PNG ou WEBP.") from e
    sortie = BytesIO()
    carre.save(sortie, "JPEG", quality=85)
    return sortie.getvalue()
