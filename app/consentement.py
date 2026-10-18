"""Consentement du patient à l'enregistrement et au traitement par IA (étapes 7.8, 7.9, 11.2, 11.4, 12.11).

Le patient écrit lui-même son nom complet, identique au dossier. Le serveur le vérifie (le navigateur aussi, mais il
peut être contourné) puis produit un PDF : texte juridique, médecin, patient, date et heure, nom tel qu'écrit. Ce
PDF est rangé dans les fichiers du dossier (`app.fichiers`) et rattaché à la consultation quand elle est créée.

Un texte par pays du cabinet (étape 12.11, `TEXTES`) : c'est le patient qui le lit, il est donc dans la langue du
pays (hébreu en Israël, français en France), quelle que soit la langue de l'interface du médecin. La phrase lue à
l'écran vient d'ici (`/api/config`) : une seule source pour l'écran et le PDF.

⚖️ Textes PROVISOIRES (`version`) : à faire valider par un avocat de chaque pays avant tout usage réel (ROADMAP
6.3d, 11.4, 12.11). Ce qu'ils affirment doit rester vrai dans le code : audio effacé après la transcription
(worker.py), texte chiffré. Les engagements du prestataire d'IA sont à vérifier dans son contrat.
"""

import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app import fichiers
from app.i18n import ErreurApi
from app.models import Consultation, Doctor, Fichier, Patient
from app.pdf import render_consentement, render_sans_enregistrement


@dataclass(frozen=True)
class Texte:
    langue: str
    version: str
    phrase: str  # lue à l'écran sous « Démarrer l'enregistrement », reprise mot pour mot dans le PDF ({medecin})
    details: tuple[tuple[str, str], ...]  # informations données au patient (rubrique, texte)
    pdf: dict[str, str]  # le reste des deux PDF (consentement, consultation sans enregistrement)


TEXTES = {
    "FR": Texte(
        langue="fr",
        version="v1-provisoire",
        phrase="Je consens à ce que le Dr {medecin} enregistre cette consultation et à ce qu'un outil d'intelligence "
               "artificielle la transcrive et la résume pour mon dossier médical. L'audio est effacé après la "
               "transcription ; le texte reste protégé par le secret médical.",
        details=(
            ("Pourquoi", "Aider le médecin à rédiger le compte-rendu de la consultation et l'ordonnance. Le médecin "
                         "relit, corrige et valide lui-même ces documents : l'outil ne prend aucune décision médicale."),
            ("Quelles données", "Les propos échangés pendant la consultation. L'enregistrement audio est effacé dès "
                                "que la transcription est terminée ; la transcription et le compte-rendu sont "
                                "conservés, chiffrés, dans le dossier médical."),
            ("Qui y a accès", "Le médecin. La rédaction du compte-rendu fait appel à un prestataire d'intelligence "
                              "artificielle soumis à des obligations de confidentialité."),
            ("Combien de temps", "Comme le reste du dossier médical (en principe 20 ans après la dernière "
                                 "consultation)."),
            ("Vos droits", "Vous pouvez refuser l'enregistrement sans aucune conséquence sur votre prise en charge, "
                           "et retirer votre consentement à tout moment pour les consultations suivantes. Vous "
                           "pouvez demander au médecin l'accès à votre dossier, sa rectification ou une copie."),
        ),
        pdf={
            "titre": "Consentement à l'enregistrement de la consultation et à son traitement par intelligence "
                     "artificielle",
            "titre_court": "Consentement",
            "informations": "Informations données au patient",
            "detail": "{titre} : {texte}",
            "recueil": "Recueil du consentement",
            "nom_ecrit": "Nom complet écrit par le patient lui-même : « {nom} »",
            "recueilli": "Recueilli le {date} à {heure} (heure {fuseau}), sur le poste du Dr {medecin}, avant le "
                         "début de l'enregistrement.",
            "pied": "Texte {version} : modèle provisoire en attente de validation juridique. Le nom écrit par le "
                    "patient tient lieu de signature. Document généré par MedScribe.",
            "sans_titre": "Consultation sans enregistrement",
            "sans_raison": "Raison indiquée par le Dr {medecin} : {pourquoi}",
            "refus": "le patient a refusé que la consultation soit enregistrée.",
            "technique": "un problème technique a empêché l'enregistrement de la consultation.",
            "sans_audio": "Aucun enregistrement audio n'a été réalisé. Les notes et le compte-rendu de cette "
                          "consultation sont rédigés par le médecin lui-même.",
            "sans_moment": "Le {date} à {heure} (heure {fuseau}), sur le poste du Dr {medecin}.",
            "sans_pied": "Modèle provisoire en attente de validation juridique. Document généré par MedScribe.",
        },
    ),
    # Israël : formulaire épicène (« /ה »), comme les formulaires médicaux israéliens. Aucune durée chiffrée ni
    # article de loi : c'est à l'avocat israélien de les fixer (loi sur les droits du patient, protection de la vie
    # privée, conservation des dossiers médicaux). Pas de parenthèses : elles sortent inversées dans un PDF de droite
    # à gauche tant que 12.11b n'est pas faite.
    "IL": Texte(
        langue="he",
        version="il-v1-provisoire",
        phrase="אני מסכים/ה להקלטת הביקור הזה אצל ד״ר {medecin}, ולכך שכלי בינה מלאכותית יתמלל ויסכם אותו עבור "
               "התיק הרפואי שלי. ההקלטה הקולית נמחקת לאחר התמלול; הטקסט נשמר בסודיות רפואית.",
        details=(
            ("מטרה", "לסייע לרופא/ה בכתיבת סיכום הביקור והמרשם. הרופא/ה קורא/ת, מתקן/ת ומאשר/ת את המסמכים האלה "
                     "בעצמו/ה: הכלי אינו מקבל שום החלטה רפואית."),
            ("אילו נתונים", "הדברים שנאמרו במהלך הביקור. ההקלטה הקולית נמחקת מיד בתום התמלול; התמלול וסיכום "
                            "הביקור נשמרים בתיק הרפואי באופן מוצפן."),
            ("למי יש גישה", "לרופא/ה. כתיבת הסיכום נעשית בעזרת ספק שירותי בינה מלאכותית המחויב לשמירת סודיות."),
            ("משך השמירה", "כמו שאר התיק הרפואי, למשך התקופה שקובע הדין לשמירת רשומות רפואיות."),
            ("הזכויות שלך", "באפשרותך לסרב להקלטה, ללא כל השפעה על הטיפול בך, ולחזור בך מהסכמתך בכל עת לגבי "
                            "הביקורים הבאים. באפשרותך לבקש מהרופא/ה לעיין במידע הרפואי שלך, לתקן אותו או לקבל "
                            "ממנו העתק."),
        ),
        pdf={
            "titre": "הסכמה להקלטת הביקור ולעיבודו באמצעות בינה מלאכותית",
            "titre_court": "הסכמה",
            "informations": "מידע שנמסר למטופל/ת",
            "detail": "{titre}: {texte}",
            "recueil": "קבלת ההסכמה",
            "nom_ecrit": 'השם המלא שכתב/ה המטופל/ת בעצמו/ה: "{nom}"',
            "recueilli": "ההסכמה התקבלה בתאריך {date} בשעה {heure} לפי שעון {fuseau}, בעמדה של ד״ר {medecin}, לפני "
                         "תחילת ההקלטה.",
            "pied": "נוסח {version}: טיוטה זמנית הממתינה לאישור משפטי. השם שכתב/ה המטופל/ת משמש במקום חתימה. "
                    "המסמך הופק על ידי MedScribe.",
            "sans_titre": "ביקור ללא הקלטה",
            "sans_raison": "הסיבה שציין/ה ד״ר {medecin}: {pourquoi}",
            "refus": "המטופל/ת סירב/ה להקלטת הביקור.",
            "technique": "תקלה טכנית מנעה את הקלטת הביקור.",
            "sans_audio": "לא בוצעה הקלטה קולית. הרשימות וסיכום הביקור נכתבים על ידי הרופא/ה בעצמו/ה.",
            "sans_moment": "בתאריך {date} בשעה {heure} לפי שעון {fuseau}, בעמדה של ד״ר {medecin}.",
            "sans_pied": "טיוטה זמנית הממתינה לאישור משפטי. המסמך הופק על ידי MedScribe.",
        },
    ),
}
VALIDITE = timedelta(hours=12)  # un consentement recueilli au démarrage sert à la consultation qui suit, pas au-delà

REFUSE = "serveur.consentement_refuse"  # clés des messages (textes dans static/langues/*.json)
INUTILISABLE = "serveur.consentement_inutilisable"


def texte(doctor: Doctor) -> Texte:
    """Texte juridique du pays du cabinet (jamais de la langue de l'interface du médecin)."""
    return TEXTES[doctor.pays]


def pour_l_ecran() -> dict:
    """Phrase de chaque pays pour l'écran (`/api/config`) : le navigateur choisit celle du cabinet."""
    return {code: {"phrase": t.phrase, "langue": t.langue} for code, t in TEXTES.items()}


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
    pdf = render_consentement(doctor, patient, texte(doctor), nom_ecrit, moment)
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
    pdf = render_sans_enregistrement(doctor, patient, texte(doctor), raison, moment)
    return fichiers.enregistrer(db, doctor.id, patient, pdf, f"sans_enregistrement_{moment:%Y-%m-%d_%H%M}.pdf",
                                "consentement")


def lier(f: Fichier, c: Consultation) -> None:
    f.consultation_id = c.id
