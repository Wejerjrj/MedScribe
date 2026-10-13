"""Étape 8.3 : photo du médecin (pastille du compte en haut à droite, page « Mon compte »).

Le serveur ne garde jamais le fichier envoyé : il le recadre (carré 256 px) et le ré-encode en JPEG, ce qui retire
les métadonnées (position GPS de l'appareil photo...) et neutralise un fichier piégé.
"""

import base64
from io import BytesIO

import pytest
from PIL import Image

from tests.conftest import make_doctor


def image(fmt="PNG", taille=(600, 400), mode="RGB", **options) -> bytes:
    buf = BytesIO()
    Image.new(mode, taille, "teal" if mode == "RGB" else 0).save(buf, fmt, **options)
    return buf.getvalue()


def envoyer(client, auth, contenu: bytes, nom="photo.png", type_="image/png"):
    return client.put("/api/auth/photo", files={"photo": (nom, contenu, type_)}, headers=auth)


def photo_recue(client, auth) -> Image.Image:
    r = client.get("/api/auth/photo", headers=auth)
    assert r.status_code == 200, r.text
    entete, donnees = r.json()["photo"].split(",", 1)
    assert entete == "data:image/jpeg;base64"
    return Image.open(BytesIO(base64.b64decode(donnees)))


def test_photo_is_cropped_to_a_small_jpeg_square(client, auth):
    assert client.get("/api/auth/me", headers=auth).json()["a_photo"] is False
    r = envoyer(client, auth, image())
    assert r.status_code == 200 and r.json()["a_photo"] is True
    img = photo_recue(client, auth)
    assert img.format == "JPEG" and img.size == (256, 256)


@pytest.mark.parametrize("fmt,type_", [("JPEG", "image/jpeg"), ("WEBP", "image/webp")])
def test_jpeg_and_webp_are_accepted(client, auth, fmt, type_):
    assert envoyer(client, auth, image(fmt), f"photo.{fmt.lower()}", type_).status_code == 200


def test_camera_metadata_is_removed(client, auth):
    exif = Image.Exif()
    exif[0x010E] = "Cabinet du Dr X, 12 rue des Lilas"  # ImageDescription (comme une position GPS)
    envoyer(client, auth, image("JPEG", exif=exif.tobytes()), "photo.jpg", "image/jpeg")
    assert dict(photo_recue(client, auth).getexif()) == {}


@pytest.mark.parametrize("contenu", [b"pas une image", image("GIF"), image("BMP")], ids=["texte", "gif", "bmp"])
def test_other_files_are_refused(client, auth, contenu):
    assert envoyer(client, auth, contenu).status_code == 415
    assert client.get("/api/auth/me", headers=auth).json()["a_photo"] is False


def test_oversized_file_is_refused(client, auth):
    assert envoyer(client, auth, b"\x89PNG" + b"0" * (5 * 1024 * 1024)).status_code == 413


def test_image_bomb_is_refused(client, auth):
    """Petit fichier, dimensions gigantesques : décodée, l'image saturerait la mémoire du serveur."""
    bombe = image("PNG", (10000, 10000), mode="1")
    assert len(bombe) < 5 * 1024 * 1024
    assert envoyer(client, auth, bombe).status_code == 415


def test_photo_can_be_removed(client, auth):
    envoyer(client, auth, image())
    r = client.delete("/api/auth/photo", headers=auth)
    assert r.status_code == 200 and r.json()["a_photo"] is False
    assert client.get("/api/auth/photo", headers=auth).status_code == 404


def test_each_doctor_sees_only_their_own_photo(client, auth):
    envoyer(client, auth, image())
    autre = make_doctor(client, "autre@example.com")
    assert client.get("/api/auth/photo", headers=autre).status_code == 404


def test_photo_requires_login_and_is_traced(client, auth):
    assert client.put("/api/auth/photo", files={"photo": ("p.png", image(), "image/png")}).status_code == 401
    assert client.get("/api/auth/photo").status_code == 401
    envoyer(client, auth, image())
    client.delete("/api/auth/photo", headers=auth)
    actions = [a["action"] for a in client.get("/api/audit", headers=auth).json()]
    assert "update_photo" in actions and "delete_photo" in actions
