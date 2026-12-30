"""Files of the patient record (step 11.3): consent PDFs (11.4), received medical documents (11.10).

The only place that saves a file: check (a real, whole PDF, size), cleaned name, encryption (columns of `models.Fichier`),
log without content. Reading goes through `routers/fichiers.py` (the patient's doctor only).
"""

import re
import unicodedata

from sqlalchemy.orm import Session

from app import audit
from app.config import get_settings
from app.i18n import t
from app.models import Fichier, Patient

CATEGORIES = ("consentement", "document")
TYPE_PDF = "application/pdf"
NOM_MAX = 200


class FichierInvalide(ValueError):
    """Message meant for the doctor (returned as it is by the API)."""


def taille_max() -> int:
    return get_settings().max_fichier_mb * 1024 * 1024


def verifier_pdf(contenu: bytes) -> None:
    """A real, whole PDF: the "%PDF-" header at the start (the standard tolerates it within the first 1,024 bytes) and the
    "%%EOF" end mark (missing from a cut upload). A file renamed to .pdf (image, web page) is refused."""
    if not contenu:
        raise FichierInvalide(t("serveur.fichier_vide"))
    if len(contenu) > taille_max():
        raise FichierInvalide(t("serveur.fichier_trop_gros", max=get_settings().max_fichier_mb))
    if b"%PDF-" not in contenu[:1024]:
        raise FichierInvalide(t("serveur.fichier_pas_pdf"))
    if b"%%EOF" not in contenu[-2048:]:
        raise FichierInvalide(t("serveur.pdf_abime"))


def nom_propre(nom: str) -> str:
    """Name displayed and offered for download: without folders ("../", "C:\\"), without control characters, 200
    characters at most, ending in .pdf."""
    nom = re.split(r"[\\/]", nom or "")[-1]
    nom = "".join(c for c in nom if unicodedata.category(c)[0] != "C").strip(" .")
    if not nom.lower().endswith(".pdf"):
        nom = (nom or "document") + ".pdf"
    if len(nom) > NOM_MAX:
        nom = nom[:NOM_MAX - 4] + nom[-4:]
    return nom


def enregistrer(db: Session, doctor_id: int, patient: Patient, contenu: bytes, nom: str, categorie: str) -> Fichier:
    """Checks, then saves a PDF in the patient's record (the caller has checked that the patient belongs to the doctor,
    and commits). Raises FichierInvalide if the file is refused."""
    if categorie not in CATEGORIES:
        raise ValueError(f"Catégorie de fichier inconnue : {categorie}")
    verifier_pdf(contenu)
    f = Fichier(doctor_id=doctor_id, patient_id=patient.id, categorie=categorie, nom=nom_propre(nom),
                type_mime=TYPE_PDF, taille=len(contenu), contenu=contenu,
                statut="a_relire" if categorie == "document" else None)  # received document: to review (step 11.10)
    db.add(f)
    db.flush()
    audit.log(db, doctor_id, "fichier_ajout", "fichier", f.id)
    return f
