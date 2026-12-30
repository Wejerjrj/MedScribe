"""Step 17.3e: the patient's photo on their file (to recognise them in the waiting room).

Like the doctor's photo (step 8.3): never the uploaded file as is (re-encoded 256 px JPEG square, without metadata); in
addition, it is patient data: encrypted in the database, isolated per doctor, logged, erased with the patient.
"""

import base64
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import text

from app.database import SessionLocal
from tests.conftest import make_doctor
from tests.test_photo import image


def envoyer(client, auth, pid, contenu: bytes, nom="photo.png", type_="image/png"):
    return client.put(f"/api/patients/{pid}/photo", files={"photo": (nom, contenu, type_)}, headers=auth)


def test_photo_is_cropped_encrypted_and_announced_on_the_patient(client, auth, patient):
    pid = patient["id"]
    assert patient["a_photo"] is False
    r = envoyer(client, auth, pid, image())
    assert r.status_code == 200, r.text
    assert r.json()["a_photo"] is True and client.get(f"/api/patients/{pid}", headers=auth).json()["a_photo"] is True
    r = client.get(f"/api/patients/{pid}/photo", headers=auth)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    entete, donnees = r.json()["photo"].split(",", 1)
    img = Image.open(BytesIO(base64.b64decode(donnees)))
    assert entete == "data:image/jpeg;base64" and img.format == "JPEG" and img.size == (256, 256)
    with SessionLocal() as db:  # encrypted: no readable JPEG in the database
        brut = db.execute(text("SELECT photo FROM patients WHERE id = :id"), {"id": pid}).scalar_one()
    assert b"\xff\xd8\xff" not in bytes(brut) and b"JFIF" not in bytes(brut)


def test_camera_metadata_is_removed(client, auth, patient):
    exif = Image.Exif()
    exif[0x010E] = "Domicile du patient, 3 rue Herzl"
    envoyer(client, auth, patient["id"], image("JPEG", exif=exif.tobytes()), "photo.jpg", "image/jpeg")
    donnees = client.get(f"/api/patients/{patient['id']}/photo", headers=auth).json()["photo"].split(",", 1)[1]
    assert dict(Image.open(BytesIO(base64.b64decode(donnees))).getexif()) == {}


@pytest.mark.parametrize("contenu", [b"pas une image", image("GIF")], ids=["texte", "gif"])
def test_other_files_are_refused(client, auth, patient, contenu):
    assert envoyer(client, auth, patient["id"], contenu).status_code == 415
    assert client.get(f"/api/patients/{patient['id']}", headers=auth).json()["a_photo"] is False


def test_too_heavy_file_is_refused(client, auth, patient):
    r = envoyer(client, auth, patient["id"], b"0" * (5 * 1024 * 1024 + 1))
    assert r.status_code == 413


def test_no_photo_is_a_404_and_delete_removes_it(client, auth, patient):
    pid = patient["id"]
    assert client.get(f"/api/patients/{pid}/photo", headers=auth).status_code == 404
    envoyer(client, auth, pid, image())
    r = client.delete(f"/api/patients/{pid}/photo", headers=auth)
    assert r.status_code == 200 and r.json()["a_photo"] is False
    assert client.get(f"/api/patients/{pid}/photo", headers=auth).status_code == 404


def test_another_doctor_cannot_see_or_change_the_photo(client, auth, patient):
    pid = patient["id"]
    envoyer(client, auth, pid, image())
    autre = make_doctor(client, "autre@example.com")
    assert client.get(f"/api/patients/{pid}/photo", headers=autre).status_code == 404
    assert envoyer(client, autre, pid, image()).status_code == 404
    assert client.delete(f"/api/patients/{pid}/photo", headers=autre).status_code == 404
    assert client.get(f"/api/patients/{pid}/photo", headers=auth).status_code == 200


def test_photo_changes_are_audited(client, auth, patient):
    pid = patient["id"]
    envoyer(client, auth, pid, image())
    client.delete(f"/api/patients/{pid}/photo", headers=auth)
    with SessionLocal() as db:
        actions = db.execute(text("SELECT action FROM audit_logs WHERE entity_id = :id"), {"id": pid}).scalars().all()
    assert "patient_photo" in actions and "patient_photo_supprimee" in actions


def test_patient_list_does_not_carry_the_image(client, auth, patient):
    """The list of patients only says whether there is a photo (never the image: a fast list, nothing heavy)."""
    envoyer(client, auth, patient["id"], image())
    r = client.get("/api/patients", headers=auth)
    assert r.status_code == 200 and "base64" not in r.text and "/9j/" not in r.text
