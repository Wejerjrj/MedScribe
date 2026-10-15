"""Fichiers du dossier patient (étape 11.3) : PDF de consentement (11.4), documents médicaux reçus (11.10).

Seul endroit qui enregistre un fichier : contrôle (vrai PDF entier, taille), nom nettoyé, chiffrement (colonnes
de `models.Fichier`), journal sans contenu. La lecture passe par `routers/fichiers.py` (médecin du patient seulement).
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
    """Message destiné au médecin (renvoyé tel quel par l'API)."""


def taille_max() -> int:
    return get_settings().max_fichier_mb * 1024 * 1024


def verifier_pdf(contenu: bytes) -> None:
    """Un vrai PDF, entier : l'en-tête « %PDF- » au début (la norme le tolère dans les 1 024 premiers octets) et la
    marque de fin « %%EOF » (absente d'un envoi coupé). Un fichier renommé en .pdf (image, page web) est refusé."""
    if not contenu:
        raise FichierInvalide(t("serveur.fichier_vide"))
    if len(contenu) > taille_max():
        raise FichierInvalide(t("serveur.fichier_trop_gros", max=get_settings().max_fichier_mb))
    if b"%PDF-" not in contenu[:1024]:
        raise FichierInvalide(t("serveur.fichier_pas_pdf"))
    if b"%%EOF" not in contenu[-2048:]:
        raise FichierInvalide(t("serveur.pdf_abime"))


def nom_propre(nom: str) -> str:
    """Nom affiché et proposé au téléchargement : sans dossier (« ../ », « C:\\ »), sans caractère de contrôle,
    200 caractères au plus, terminé par .pdf."""
    nom = re.split(r"[\\/]", nom or "")[-1]
    nom = "".join(c for c in nom if unicodedata.category(c)[0] != "C").strip(" .")
    if not nom.lower().endswith(".pdf"):
        nom = (nom or "document") + ".pdf"
    if len(nom) > NOM_MAX:
        nom = nom[:NOM_MAX - 4] + nom[-4:]
    return nom


def enregistrer(db: Session, doctor_id: int, patient: Patient, contenu: bytes, nom: str, categorie: str) -> Fichier:
    """Contrôle puis enregistre un PDF dans le dossier du patient (l'appelant a vérifié que le patient appartient au
    médecin, et fait le commit). Lève FichierInvalide si le fichier est refusé."""
    if categorie not in CATEGORIES:
        raise ValueError(f"Catégorie de fichier inconnue : {categorie}")
    verifier_pdf(contenu)
    f = Fichier(doctor_id=doctor_id, patient_id=patient.id, categorie=categorie, nom=nom_propre(nom),
                type_mime=TYPE_PDF, taille=len(contenu), contenu=contenu,
                statut="a_relire" if categorie == "document" else None)  # document reçu : à relire (étape 11.10)
    db.add(f)
    db.flush()
    audit.log(db, doctor_id, "fichier_ajout", "fichier", f.id)
    return f
