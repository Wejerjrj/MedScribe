"""The doctor's photo: the uploaded file is never kept as it is.

It is decoded, cropped to a square and re-encoded as JPEG: the metadata (GPS position of the camera, model...) disappears and
a booby-trapped file does not survive the re-encoding.
"""

import warnings
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.i18n import t

PHOTO_MAX_OCTETS = 5 * 1024 * 1024
PHOTO_COTE = 256  # pixels : assez pour l'affichage (pastille, page « Mon compte »), ~15 Ko en base
FORMATS = {"JPEG", "PNG", "WEBP"}
PIXELS_MAX = 40_000_000  # beyond this, a "bomb" (small file, gigantic image) would fill the memory when decoded


class PhotoInvalide(ValueError):
    pass


def ouvrir(contenu: bytes) -> Image.Image:
    """Image decoded and turned the right way up, after the checks (format, dimensions). Raises PhotoInvalide.
    Also used for the doctor's signature (app/signatures.py)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)  # alerte de Pillow = refus, pas un log
            # Reading of the header only, and only by the JPEG / PNG / WEBP readers (14.3a: Pillow's flaws are often in the
            # other formats, TIFF, GIF, EPS..., which this way never read a single byte).
            img = Image.open(BytesIO(contenu), formats=sorted(FORMATS))
        with img:
            if img.format not in FORMATS:
                raise PhotoInvalide(t("serveur.photo_format"))
            if img.width * img.height > PIXELS_MAX:
                raise PhotoInvalide(t("serveur.photo_trop_grande"))
            return ImageOps.exif_transpose(img)  # phone photo: turned the right way up before the EXIF is dropped
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise PhotoInvalide(t("serveur.photo_illisible")) from e


def normaliser(contenu: bytes) -> bytes:
    """Square JPEG of PHOTO_COTE px, without metadata. Raises PhotoInvalide if it is not an acceptable photo."""
    carre = ImageOps.fit(ouvrir(contenu).convert("RGB"), (PHOTO_COTE, PHOTO_COTE))
    sortie = BytesIO()
    carre.save(sortie, "JPEG", quality=85)
    return sortie.getvalue()
