"""Étape 12.7 (remarque R3, choix 2A du propriétaire) : signature du médecin, dessinée à l'écran ou prise en photo,
demandée à l'inscription (« plus tard » possible), modifiable dans « Mon compte », chiffrée, apposée comme un tampon
sur ses PDF (compte-rendu, ordonnance, certificat / courrier, résumé médical ; jamais sur le consentement du patient).

Le fichier envoyé n'est jamais gardé tel quel : le fond (papier, ombre de la photo) est retiré, seule l'encre reste,
recadrée au plus juste, en PNG transparent."""

import base64
import re
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader
from sqlalchemy import text

from app import consentement, pdf
from app.database import SessionLocal, engine
from app.models import AuditLog, Consultation, Doctor, Patient
from tests.conftest import make_doctor

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")
CSS = (Path(__file__).parent.parent / "app" / "static" / "style.css").read_text(encoding="utf-8")
ENCRE = (20, 33, 61)


def _octets(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def _traits(dessin: ImageDraw.ImageDraw, x0: int, y0: int, couleur, largeur: int) -> None:
    """Une signature : une boucle et un long paraphe, sur une zone d'environ 1000 x 200 px à partir de (x0, y0)."""
    dessin.line([(x0, y0 + 150), (x0 + 80, y0), (x0 + 160, y0 + 180), (x0 + 260, y0 + 40), (x0 + 380, y0 + 160),
                 (x0 + 520, y0 + 60), (x0 + 700, y0 + 140), (x0 + 1000, y0 + 100)], fill=couleur, width=largeur)
    dessin.line([(x0 + 100, y0 + 200), (x0 + 900, y0 + 190)], fill=couleur, width=largeur)


def photo_de_signature() -> bytes:
    """Photo au téléphone : papier gris, éclairage inégal (plus sombre à droite), encre bleu foncé."""
    img = Image.new("RGB", (1600, 1000))
    for x in range(1600):
        gris = 215 - x * 70 // 1600  # de 215 (gauche) à 145 (droite) : l'ombre de la main ou du téléphone
        img.paste((gris, gris, gris - 5), (x, 0, x + 1, 1000))
    _traits(ImageDraw.Draw(img), 300, 400, (30, 40, 90), 7)
    return _octets(img, "JPEG")


def dessin_a_l_ecran() -> bytes:
    """Ce qu'envoie le cadre de dessin de l'interface : fond transparent, traits foncés."""
    img = Image.new("RGBA", (1200, 400), (0, 0, 0, 0))
    _traits(ImageDraw.Draw(img), 100, 80, (*ENCRE, 255), 5)
    return _octets(img)


def envoyer(client, auth, contenu: bytes, nom="signature.png", type_="image/png"):
    return client.put("/api/auth/signature", files={"signature": (nom, contenu, type_)}, headers=auth)


def signature_recue(client, auth) -> Image.Image:
    r = client.get("/api/auth/signature", headers=auth)
    assert r.status_code == 200, r.text
    entete, donnees = r.json()["signature"].split(",", 1)
    assert entete == "data:image/png;base64"
    return Image.open(BytesIO(base64.b64decode(donnees)))


def _encre(img: Image.Image) -> float:
    """Part des pixels d'encre (presque opaques) dans l'image."""
    alpha = img.getchannel("A")
    return sum(1 for a in alpha.get_flattened_data() if a > 128) / (img.width * img.height)


@pytest.mark.parametrize("contenu,type_", [(photo_de_signature(), "image/jpeg"), (dessin_a_l_ecran(), "image/png")],
                         ids=["photo", "dessin"])
def test_only_the_ink_is_kept_cropped_on_a_transparent_background(client, auth, contenu, type_):
    assert client.get("/api/auth/me", headers=auth).json()["a_signature"] is False
    r = envoyer(client, auth, contenu, type_=type_)
    assert r.status_code == 200, r.text
    assert r.json()["a_signature"] is True
    img = signature_recue(client, auth)
    assert img.format == "PNG" and img.mode == "RGBA"
    assert img.width <= 900 and img.height <= 300
    # Recadrée sur l'encre (signature ~5 fois plus large que haute), pas sur la feuille entière (1,6 ou 3).
    assert 3.8 < img.width / img.height < 6.5
    coins = [(0, 0), (img.width - 1, 0), (0, img.height - 1), (img.width - 1, img.height - 1)]
    assert all(img.getpixel(c)[3] == 0 for c in coins)
    # L'ombre de la photo (côté droit plus sombre) n'est pas devenue de l'encre : seuls les traits restent.
    assert 0.02 < _encre(img) < 0.30
    assert max(img.getchannel("A").get_flattened_data()) == 255


def test_signature_is_encrypted_in_the_database(client, auth):
    envoyer(client, auth, dessin_a_l_ecran())
    with engine.connect() as conn:
        brut = conn.execute(text("SELECT signature FROM doctors")).scalar_one()
    # Jeton Fernet (base64) : la marque binaire d'un PNG ne peut pas y figurer ; déchiffré, c'est bien le PNG.
    assert brut and b"\x89PNG" not in bytes(brut)
    with SessionLocal() as db:
        assert db.query(Doctor).one().signature.startswith(b"\x89PNG")


@pytest.mark.parametrize("contenu,cle", [
    (_octets(Image.new("RGB", (1200, 800), (205, 205, 200)), "JPEG"), "serveur.signature_vide"),
    (_octets(Image.new("RGBA", (1200, 400), (0, 0, 0, 0))), "serveur.signature_vide"),
    # Pas une signature sur une feuille blanche (damier : la moitié de l'image serait de « l'encre »).
    (_octets(Image.frombytes("L", (8, 8), bytes(255 * ((x + y) % 2) for y in range(8) for x in range(8)))
             .resize((1200, 1200), Image.NEAREST)), "serveur.signature_fond"),
], ids=["feuille_blanche", "cadre_vide", "pas_une_signature"])
def test_an_image_without_a_clear_signature_is_refused(client, auth, contenu, cle):
    r = envoyer(client, auth, contenu)
    assert r.status_code == 422 and r.json()["code"] == cle
    assert client.get("/api/auth/me", headers=auth).json()["a_signature"] is False


@pytest.mark.parametrize("contenu", [b"pas une image", _octets(Image.new("RGB", (300, 100), "white"), "GIF")],
                         ids=["texte", "gif"])
def test_other_files_are_refused(client, auth, contenu):
    assert envoyer(client, auth, contenu).status_code == 415


def test_oversized_file_is_refused(client, auth):
    assert envoyer(client, auth, b"\x89PNG" + b"0" * (5 * 1024 * 1024)).status_code == 413


def test_signature_can_be_replaced_and_removed_and_is_logged(client, auth):
    assert client.get("/api/auth/signature", headers=auth).json()["code"] == "serveur.aucune_signature"
    envoyer(client, auth, dessin_a_l_ecran())
    envoyer(client, auth, photo_de_signature(), type_="image/jpeg")
    r = client.delete("/api/auth/signature", headers=auth)
    assert r.status_code == 200 and r.json()["a_signature"] is False
    assert client.get("/api/auth/signature", headers=auth).status_code == 404
    with SessionLocal() as db:
        actions = [a.action for a in db.query(AuditLog).order_by(AuditLog.id) if "signature" in a.action]
    assert actions == ["update_signature", "update_signature", "delete_signature"]


def test_each_doctor_sees_only_their_own_signature(client, auth):
    envoyer(client, auth, dessin_a_l_ecran())
    autre = make_doctor(client, "autre@example.com")
    assert client.get("/api/auth/me", headers=autre).json()["a_signature"] is False
    assert client.get("/api/auth/signature", headers=autre).status_code == 404


# ---------- Le tampon sur les PDF ----------

def _images(contenu: bytes) -> int:
    return sum(len(page.images) for page in PdfReader(BytesIO(contenu)).pages)


def _pdfs_du_medecin(client, auth) -> dict[str, bytes]:
    p = client.post("/api/patients", json={"nom": "Martin", "prenom": "Lucie"}, headers=auth).json()
    with SessionLocal() as db:
        c = Consultation(patient_id=p["id"], source="texte", status="validated", validated_at=datetime.now(UTC),
                         compte_rendu={"motif_consultation": "Toux", "symptomes": [], "diagnostic_presume": "Bronchite"},
                         ordonnance={"medicaments": [{"nom": "Paracétamol 1 g", "posologie": "3 fois par jour"}],
                                     "examens_a_realiser": [], "recommandations_generales": ""})
        db.add(c)
        db.commit()
        cid = c.id
    reponses = {
        "compte_rendu": client.get(f"/api/consultations/{cid}/pdf?kind=cr", headers=auth),
        "ordonnance": client.get(f"/api/consultations/{cid}/pdf?kind=ordonnance", headers=auth),
        "certificat": client.post("/api/copilot/document/pdf", headers=auth, json={
            "titre": "Certificat médical", "contenu": "Je soussigné certifie...", "patient_id": p["id"]}),
        "resume": client.get(f"/api/patients/{p['id']}/resume-medical", headers=auth),
    }
    assert all(r.status_code == 200 for r in reponses.values()), {k: r.text for k, r in reponses.items()}
    with SessionLocal() as db:
        doctor, patient = db.query(Doctor).one(), db.get(Patient, p["id"])
        moment = datetime.now(UTC)
        reponses_pdf = {k: r.content for k, r in reponses.items()}
        reponses_pdf["consentement"] = pdf.render_consentement(
            doctor, patient, consentement.phrase(doctor.full_name), consentement.DETAILS, "Lucie Martin", moment,
            consentement.VERSION_TEXTE)
        reponses_pdf["sans_enregistrement"] = pdf.render_sans_enregistrement(doctor, patient, "refus", moment)
    return reponses_pdf


def test_signature_is_stamped_on_the_doctors_pdfs_but_never_on_the_patients_consent(client, auth):
    sans = _pdfs_du_medecin(client, auth)
    assert all(_images(contenu) == 0 for contenu in sans.values())
    envoyer(client, auth, dessin_a_l_ecran())
    avec = _pdfs_du_medecin(client, auth)
    assert {k: _images(v) for k, v in avec.items()} == {
        "compte_rendu": 1, "ordonnance": 1, "certificat": 1, "resume": 1, "consentement": 0, "sans_enregistrement": 0}


def test_removed_signature_leaves_the_blank_space_to_sign_by_hand(client, auth):
    envoyer(client, auth, dessin_a_l_ecran())
    client.delete("/api/auth/signature", headers=auth)
    pdfs = _pdfs_du_medecin(client, auth)
    assert _images(pdfs["ordonnance"]) == 0
    assert "Signature" in PdfReader(BytesIO(pdfs["ordonnance"])).pages[-1].extract_text()


def test_signature_is_not_loaded_on_every_request():
    """Lue seulement quand il le faut (PDF, « Mon compte ») : pas déchiffrée à chaque requête du médecin."""
    assert Doctor.signature.property.deferred


# ---------- Interface ----------

def _fonction(nom: str) -> str:
    debut = SOURCE.index(f"function {nom}(")
    return SOURCE[debut:SOURCE.index("\n}\n", debut)]


def test_signature_is_asked_right_after_registration_with_a_later_option():
    inscription = _fonction("renderAuth")
    assert inscription.index('"/auth/register"') < inscription.index('"#/signature"')
    assert 'kind === "signature"' in SOURCE
    page = _fonction("viewSignature")
    assert 'tr("signature.plus_tard")' in page and "panneauSignature(" in page


def test_signature_can_be_drawn_or_photographed_and_changed_in_my_account():
    panneau = _fonction("panneauSignature")
    for attendu in ('"canvas"', "pointerdown", "pointermove", "setPointerCapture", "toBlob", '"/auth/signature"',
                    'type: "file"', 'method: "DELETE"', 'tr("signature.effacer")', 'tr("signature.changer")'):
        assert attendu in panneau, attendu
    # Signature déjà enregistrée : le cadre de dessin est rangé jusqu'au clic sur « Changer ».
    assert "editeur.hidden = Boolean(image)" in panneau
    assert "panneauSignature(" in _fonction("viewSecurity")
    # Signer au doigt sur un téléphone ne doit pas faire défiler la page.
    assert re.search(r"\.signature-toile\s*\{[^}]*touch-action:\s*none", CSS)
