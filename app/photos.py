"""Photo du médecin : le fichier envoyé n'est jamais conservé tel quel.

Il est décodé, recadré en carré et ré-encodé en JPEG : les métadonnées (position GPS de l'appareil photo, modèle...)
disparaissent et un fichier piégé ne survit pas au ré-encodage.
"""

import warnings
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.i18n import t

PHOTO_MAX_OCTETS = 5 * 1024 * 1024
PHOTO_COTE = 256  # pixels : assez pour l'affichage (pastille, page « Mon compte »), ~15 Ko en base
FORMATS = {"JPEG", "PNG", "WEBP"}
PIXELS_MAX = 40_000_000  # au-delà, une « bombe » (petit fichier, image gigantesque) saturerait la mémoire au décodage


class PhotoInvalide(ValueError):
    pass


def ouvrir(contenu: bytes) -> Image.Image:
    """Image décodée et remise à l'endroit, après les contrôles (format, dimensions). Lève PhotoInvalide.
    Sert aussi à la signature du médecin (app/signatures.py)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)  # alerte de Pillow = refus, pas un log
            # Lecture de l'en-tête seulement, et par les seuls lecteurs JPEG / PNG / WEBP (14.3a : les failles de Pillow
            # se trouvent souvent dans les autres formats, TIFF, GIF, EPS... qui ne lisent ainsi jamais un octet).
            img = Image.open(BytesIO(contenu), formats=sorted(FORMATS))
        with img:
            if img.format not in FORMATS:
                raise PhotoInvalide(t("serveur.photo_format"))
            if img.width * img.height > PIXELS_MAX:
                raise PhotoInvalide(t("serveur.photo_trop_grande"))
            return ImageOps.exif_transpose(img)  # photo de téléphone : remise à l'endroit avant d'oublier l'EXIF
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise PhotoInvalide(t("serveur.photo_illisible")) from e


def normaliser(contenu: bytes) -> bytes:
    """JPEG carré de PHOTO_COTE px, sans métadonnées. Lève PhotoInvalide si ce n'est pas une photo acceptable."""
    carre = ImageOps.fit(ouvrir(contenu).convert("RGB"), (PHOTO_COTE, PHOTO_COTE))
    sortie = BytesIO()
    carre.save(sortie, "JPEG", quality=85)
    return sortie.getvalue()
