"""Étape 11.3 : fichiers du dossier patient (PDF de consentement en 11.4, documents médicaux reçus en 11.10).

Contenu et nom chiffrés en base, accès réservé au médecin du patient (même 404 qu'un fichier inexistant), invisible
quand le patient est archivé, effacé avec le patient, inclus dans l'export complet du dossier, chaque lecture journalisée sans
contenu. Seuls de vrais PDF entiers sont acceptés, avec une taille maximale."""

import base64
from io import BytesIO

import pytest
from reportlab.pdfgen import canvas
from sqlalchemy import text

from app import fichiers
from app.database import SessionLocal
from app.models import AuditLog, Fichier, Patient
from tests.conftest import TEXTE, make_doctor


def un_pdf(texte: str = "Hémoglobine 13,5 g/dL") -> bytes:
    """Un vrai PDF (reportlab, comme ceux de l'application)."""
    tampon = BytesIO()
    page = canvas.Canvas(tampon)
    page.drawString(72, 720, texte)
    page.save()
    return tampon.getvalue()


def ajouter(patient_id: int, contenu: bytes | None = None, nom: str = "bilan sanguin.pdf",
            categorie: str = "document") -> int:
    with SessionLocal() as db:
        p = db.get(Patient, patient_id)
        f = fichiers.enregistrer(db, p.doctor_id, p, contenu if contenu is not None else un_pdf(), nom, categorie)
        db.commit()
        return f.id


def journal(action: str) -> list[AuditLog]:
    with SessionLocal() as db:
        return db.query(AuditLog).filter(AuditLog.action == action).all()


# ---------- Contrôle du fichier ----------

def test_a_real_pdf_is_accepted():
    fichiers.verifier_pdf(un_pdf())  # ne lève rien


@pytest.mark.parametrize("contenu, message", [
    (b"", "vide"),
    (b"\x89PNG\r\n\x1a\n" + b"\0" * 100, "pas un PDF"),
    (b"<html><body>Bilan</body></html>", "pas un PDF"),
    (b"%PDF-1.4\n1 0 obj\n<< >>\nendobj\n", "incomplet"),  # envoi coupé : pas de fin de fichier
])
def test_anything_else_is_refused(contenu, message):
    with pytest.raises(fichiers.FichierInvalide, match=message):
        fichiers.verifier_pdf(contenu)


def test_size_limit(monkeypatch):
    pdf = un_pdf()
    monkeypatch.setattr(fichiers, "taille_max", lambda: len(pdf) - 1)
    with pytest.raises(fichiers.FichierInvalide, match="trop volumineux"):
        fichiers.verifier_pdf(pdf)


@pytest.mark.parametrize("nom, attendu", [
    ("bilan sanguin.pdf", "bilan sanguin.pdf"),
    ("../../etc/passwd.pdf", "passwd.pdf"),
    ("C:\\Users\\x\\radio thorax.PDF", "radio thorax.PDF"),
    ("compte\u0000rendu\n.pdf", "compterendu.pdf"),
    ("resultats", "resultats.pdf"),
    ("", "document.pdf"),
    ("a" * 300 + ".pdf", "a" * 196 + ".pdf"),
])
def test_file_name_is_cleaned(nom, attendu):
    assert fichiers.nom_propre(nom) == attendu


def test_unknown_category_is_refused(client, auth, patient):
    with pytest.raises(ValueError):
        ajouter(patient["id"], categorie="photo")


# ---------- Stockage ----------

def test_content_and_name_are_encrypted_at_rest(client, auth, patient):
    fid = ajouter(patient["id"], un_pdf("Glycémie 1,02 g/L"), nom="glycemie_dupont.pdf")
    with SessionLocal() as db:
        contenu, nom = db.execute(text("SELECT contenu, nom FROM fichiers WHERE id = :i"), {"i": fid}).one()
    brut = contenu if isinstance(contenu, bytes) else bytes(contenu)
    assert b"%PDF" not in brut and b"Glyc" not in brut
    assert "dupont" not in nom and "glycemie" not in nom


def test_listing_gives_metadata_newest_first(client, auth, patient):
    premier = ajouter(patient["id"], nom="consentement.pdf", categorie="consentement")
    second = ajouter(patient["id"], nom="radio.pdf")
    r = client.get(f"/api/patients/{patient['id']}/fichiers", headers=auth)
    assert r.status_code == 200
    assert [f["id"] for f in r.json()] == [second, premier]
    f = r.json()[0]
    assert f["nom"] == "radio.pdf" and f["categorie"] == "document" and f["taille"] > 0 and f["created_at"]
    assert "contenu" not in f


def test_download_returns_the_same_pdf_and_is_logged(client, auth, patient):
    pdf = un_pdf()
    fid = ajouter(patient["id"], pdf, nom="bilan sanguin.pdf")
    r = client.get(f"/api/fichiers/{fid}", headers=auth)
    assert r.status_code == 200
    assert r.content == pdf
    assert r.headers["content-type"] == "application/pdf"
    assert "bilan%20sanguin.pdf" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store"
    assert [(a.entity, a.entity_id) for a in journal("fichier_lecture")] == [("fichier", fid)]
    assert [(a.entity, a.entity_id) for a in journal("fichier_ajout")] == [("fichier", fid)]


def test_other_doctor_gets_the_same_404_as_a_missing_file(client, auth, patient):
    fid = ajouter(patient["id"])
    autre = make_doctor(client, "autre@example.com")
    for url in (f"/api/fichiers/{fid}", f"/api/patients/{patient['id']}/fichiers"):
        r = client.get(url, headers=autre)
        assert r.status_code == 404
    assert client.get("/api/fichiers/999", headers=auth).json() == client.get(f"/api/fichiers/{fid}",
                                                                               headers=autre).json()
    assert client.get(f"/api/fichiers/{fid}").status_code == 401
    assert journal("fichier_lecture") == []


def test_archived_patient_files_are_hidden_then_back_on_restore(client, auth, patient, fake_llm):
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    client.post(f"/api/consultations/{c['id']}/validate", headers=auth)
    fid = ajouter(patient["id"])
    assert client.delete(f"/api/patients/{patient['id']}", headers=auth).json()["resultat"] == "archive"
    assert client.get(f"/api/fichiers/{fid}", headers=auth).status_code == 404
    assert client.get(f"/api/patients/{patient['id']}/fichiers", headers=auth).status_code == 404
    client.post(f"/api/patients/{patient['id']}/restore", headers=auth)
    assert client.get(f"/api/fichiers/{fid}", headers=auth).status_code == 200


def test_files_are_erased_with_the_patient(client, auth, patient):
    ajouter(patient["id"])
    assert client.delete(f"/api/patients/{patient['id']}", headers=auth).json()["resultat"] == "supprime"
    with SessionLocal() as db:
        assert db.query(Fichier).count() == 0


def test_full_export_contains_the_files(client, auth, patient):
    pdf = un_pdf()
    fid = ajouter(patient["id"], pdf, nom="radio.pdf")
    export = client.get(f"/api/patients/{patient['id']}/export", headers=auth).json()
    [f] = export["fichiers"]
    assert f["id"] == fid and f["nom"] == "radio.pdf"
    assert base64.b64decode(f["contenu_base64"]) == pdf


def test_listing_does_not_load_file_contents(client, auth, patient):
    """Un dossier peut contenir des dizaines de PDF de plusieurs Mo : la liste ne les déchiffre pas."""
    ajouter(patient["id"])
    with SessionLocal() as db:
        f = db.query(Fichier).one()
        assert "contenu" not in f.__dict__  # colonne différée : chargée seulement si on la lit


def test_audit_never_contains_the_name_or_content(client, auth, patient):
    fid = ajouter(patient["id"], nom="VIH_resultat.pdf")
    client.get(f"/api/fichiers/{fid}", headers=auth)
    with SessionLocal() as db:
        lignes = db.execute(text("SELECT * FROM audit_logs")).all()
    assert "VIH" not in repr(lignes)
