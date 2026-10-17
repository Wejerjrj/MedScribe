"""Consentement du patient à l'enregistrement et au traitement par IA (étapes 7.8, 7.9, 11.2, 11.4).

Le patient écrit lui-même son nom complet, identique au dossier. Le serveur le vérifie (le navigateur aussi, mais il
peut être contourné) puis produit un PDF : texte juridique, médecin, patient, date et heure, nom tel qu'écrit. Ce
PDF est rangé dans les fichiers du dossier (`app.fichiers`) et rattaché à la consultation quand elle est créée.

⚖️ Texte PROVISOIRE (VERSION_TEXTE) : à faire valider par un avocat avant tout usage réel (ROADMAP 6.3d, 11.4).
Ce qu'il affirme doit rester vrai dans le code : audio effacé après la transcription (worker.py), texte chiffré.
"""

import unicodedata
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app import fichiers
from app.i18n import ErreurApi
from app.models import Consultation, Doctor, Fichier, Patient
from app.pdf import render_consentement, render_sans_enregistrement

VERSION_TEXTE = "v1-provisoire"
# Lue à l'écran sous « Démarrer l'enregistrement » (app.js, PHRASE_CONSENTEMENT : test de synchronisation) et
# reprise mot pour mot dans le PDF.
PHRASE = ("Je consens à ce que le Dr {medecin} enregistre cette consultation et à ce qu'un outil d'intelligence "
          "artificielle la transcrive et la résume pour mon dossier médical. L'audio est effacé après la "
          "transcription ; le texte reste protégé par le secret médical.")
# Informations détaillées du PDF (provisoires, à faire valider ; les engagements du prestataire d'IA sont à vérifier
# dans son contrat).
DETAILS = (
    ("Pourquoi", "Aider le médecin à rédiger le compte-rendu de la consultation et l'ordonnance. Le médecin relit, "
                 "corrige et valide lui-même ces documents : l'outil ne prend aucune décision médicale."),
    ("Quelles données", "Les propos échangés pendant la consultation. L'enregistrement audio est effacé dès que la "
                        "transcription est terminée ; la transcription et le compte-rendu sont conservés, chiffrés, "
                        "dans le dossier médical."),
    ("Qui y a accès", "Le médecin. La rédaction du compte-rendu fait appel à un prestataire d'intelligence "
                      "artificielle soumis à des obligations de confidentialité."),
    ("Combien de temps", "Comme le reste du dossier médical (en principe 20 ans après la dernière consultation)."),
    ("Vos droits", "Vous pouvez refuser l'enregistrement sans aucune conséquence sur votre prise en charge, et "
                   "retirer votre consentement à tout moment pour les consultations suivantes. Vous pouvez demander "
                   "au médecin l'accès à votre dossier, sa rectification ou une copie."),
)
VALIDITE = timedelta(hours=12)  # un consentement recueilli au démarrage sert à la consultation qui suit, pas au-delà

REFUSE = "serveur.consentement_refuse"  # clés des messages (textes dans static/langues/*.json)
INUTILISABLE = "serveur.consentement_inutilisable"


def phrase(medecin: str) -> str:
    return PHRASE.format(medecin=medecin)


def _norm_nom(s: str) -> str:
    """Même règle que le navigateur (app.js, consentementValide) : espaces et majuscules indifférents, accents exigés."""
    return " ".join(unicodedata.normalize("NFC", s or "").split()).lower()


def exiger(patient: Patient, saisie: str) -> None:
    """Le patient a écrit son nom complet (« prénom nom » ou « nom prénom ») : vérifié AVANT tout envoi à l'IA ou
    écriture de l'audio sur le disque."""
    attendus = {_norm_nom(f"{patient.prenom} {patient.nom}"), _norm_nom(f"{patient.nom} {patient.prenom}")}
    if _norm_nom(saisie) not in attendus:
        raise ErreurApi(422, REFUSE)


def recueillir(db: Session, doctor: Doctor, patient: Patient, saisie: str, moment: datetime) -> Fichier:
    """Vérifie le nom écrit puis range le PDF de consentement dans le dossier (l'appelant fait le commit).
    `moment` : l'heure de l'appareil du médecin (`agenda.maintenant(fuseau)`), imprimée avec son fuseau."""
    exiger(patient, saisie)
    nom_ecrit = " ".join(unicodedata.normalize("NFC", saisie).split())
    pdf = render_consentement(doctor, patient, phrase(doctor.full_name), DETAILS, nom_ecrit, moment, VERSION_TEXTE)
    return fichiers.enregistrer(db, doctor.id, patient, pdf, f"consentement_{moment:%Y-%m-%d_%H%M}.pdf",
                                "consentement")


def rattacher(db: Session, doctor: Doctor, patient: Patient, consentement_id: int) -> Fichier:
    """Consentement recueilli au démarrage de l'enregistrement : il doit être celui de CE patient, de CE médecin,
    pas encore utilisé et récent. Vérifié avant d'écrire l'audio ; rattaché par `lier` une fois la consultation créée."""
    f = db.get(Fichier, consentement_id)
    if f is None or f.doctor_id != doctor.id or f.patient_id != patient.id or f.categorie != "consentement" \
            or f.consultation_id is not None:
        raise ErreurApi(422, INUTILISABLE)
    cree = f.created_at if f.created_at.tzinfo else f.created_at.replace(tzinfo=UTC)  # SQLite oublie le fuseau
    if datetime.now(UTC) - cree > VALIDITE:
        raise ErreurApi(422, INUTILISABLE)
    return f


def sans_enregistrement(db: Session, doctor: Doctor, patient: Patient, raison: str, moment: datetime) -> Fichier:
    """Consultation « Manuel » (étape 12.4) : PDF qui dit la vraie raison (refus du patient / problème technique),
    rangé dans le dossier à la place du consentement (l'appelant le lie à la consultation et fait le commit)."""
    pdf = render_sans_enregistrement(doctor, patient, raison, moment)
    return fichiers.enregistrer(db, doctor.id, patient, pdf, f"sans_enregistrement_{moment:%Y-%m-%d_%H%M}.pdf",
                                "consentement")


def lier(f: Fichier, c: Consultation) -> None:
    f.consultation_id = c.id
