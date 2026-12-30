"""The patient's consent to recording and to processing by AI (steps 7.8, 7.9, 11.2, 11.4, 12.11).

The patient types their full name themselves, identical to the record. The server checks it (the browser does too, but it can
be bypassed) and then produces a PDF: legal text, doctor, patient, date and time, the name as typed. This PDF is stored in
the record's files (`app.fichiers`) and attached to the consultation when it is created.

A single text, Israeli and in Hebrew (`TEXTE`, step 12.11; the French text was removed in 13.5c: product designed for Israel
only): the patient is the one who reads it, whatever the language of the doctor's interface. The sentence read on screen
comes from here (`/api/config`): one single source for the screen and the PDF.

⚖️ DRAFT text (`version`): to be approved by an Israeli lawyer before any real use (ROADMAP 6.3d, 11.4, 12.11, phase 14).
What it states must stay true in the code: audio erased after transcription (worker.py), text encrypted. The AI provider's
commitments are to be checked in its contract.
"""

import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app import fichiers
from app.database import en_utc
from app.i18n import ErreurApi
from app.models import Consultation, Doctor, Fichier, Patient
from app.pdf import render_consentement


@dataclass(frozen=True)
class Texte:
    langue: str
    version: str
    phrase: str  # read on screen under "Start recording", repeated word for word in the PDF ({medecin})
    details: tuple[tuple[str, str], ...]  # information given to the patient (heading, text)
    pdf: dict[str, str]  # the rest of the consent PDF


# Israel: gender-neutral form ("/ה"), like Israeli medical forms. No period in numbers and no article of law: it is for the
# Israeli lawyer to set them (patient rights law, privacy protection, medical record retention).
TEXTE = Texte(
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
    },
)
VALIDITE = timedelta(hours=12)  # a consent collected at the start is used for the consultation that follows, not beyond

REFUSE = "serveur.consentement_refuse"  # message keys (texts in static/langues/*.json)
INUTILISABLE = "serveur.consentement_inutilisable"


def texte() -> Texte:
    """Legal text read by the patient (never in the language of the doctor's interface)."""
    return TEXTE


def pour_l_ecran() -> dict:
    """Sentence read by the patient on screen (`/api/config`)."""
    return {"phrase": TEXTE.phrase, "langue": TEXTE.langue}


def _norm_nom(s: str) -> str:
    """Same rule as the browser (js/patient.js, consentementValide): spaces and capitals do not matter, accents are
    required."""
    return " ".join(unicodedata.normalize("NFC", s or "").split()).lower()


def exiger(patient: Patient, saisie: str) -> None:
    """The patient typed their full name ("first last" or "last first"): checked BEFORE anything is sent to the AI or
    audio is written to disk."""
    attendus = {_norm_nom(f"{patient.prenom} {patient.nom}"), _norm_nom(f"{patient.nom} {patient.prenom}")}
    if _norm_nom(saisie) not in attendus:
        raise ErreurApi(422, REFUSE)


def recueillir(db: Session, doctor: Doctor, patient: Patient, saisie: str, moment: datetime) -> Fichier:
    """Checks the typed name, then stores the consent PDF in the record (the caller commits).
    `moment`: the time on the doctor's device (`agenda.maintenant(fuseau)`), printed with its time zone."""
    exiger(patient, saisie)
    nom_ecrit = " ".join(unicodedata.normalize("NFC", saisie).split())
    pdf = render_consentement(doctor, patient, texte(), nom_ecrit, moment)
    return fichiers.enregistrer(db, doctor.id, patient, pdf, f"consentement_{moment:%Y-%m-%d_%H%M}.pdf",
                                "consentement")


def rattacher(db: Session, doctor: Doctor, patient: Patient, consentement_id: int) -> Fichier:
    """Consent collected when recording starts: it must be that of THIS patient, THIS doctor, not yet used and recent.
    Checked before the audio is written; attached by `lier` once the consultation is created."""
    f = db.get(Fichier, consentement_id)
    if f is None or f.doctor_id != doctor.id or f.patient_id != patient.id or f.categorie != "consentement" \
            or f.consultation_id is not None:
        raise ErreurApi(422, INUTILISABLE)
    if datetime.now(UTC) - en_utc(f.created_at) > VALIDITE:
        raise ErreurApi(422, INUTILISABLE)
    return f


def lier(f: Fichier, c: Consultation) -> None:
    f.consultation_id = c.id
