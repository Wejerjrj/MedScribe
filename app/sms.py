"""Messages to patients by text message (step 11.11): the base of appointment reminders (11.12) and of messages after results
(11.13).

`envoyer_sms` is the ONLY sending point. It refuses: patient without consent (box ticked by the doctor in the record),
missing number, old number without a country code (never guessed: a text message to the wrong number is a health data leak),
landline, number from a country other than Israel (steps 12.8, 13.5c), empty or too long text, doctor beyond their 24-hour
limit. Every message is kept in the patient's history (text and number encrypted) and logged without content.

Provider: `SMS_BACKEND=simulation` (the only one possible today) saves the message without sending anything. The real
provider plugs into `_transmettre` once an account is opened (Brevo recommended).
"""

from datetime import UTC, datetime, timedelta

import phonenumbers
from sqlalchemy import func

from app import audit, telephones
from app.config import get_settings
from app.i18n import t
from app.models import Message

SEGMENTS_MAX = 6  # beyond this, a message costs a lot and reads badly on a phone
TYPES = ("rappel_rdv", "resultats", "portail")  # portal: invitation to the patient space (17.9)
# Basic text message alphabet (GSM 03.38): 160 characters per message, 153 when the message is split. A single character
# outside this alphabet (Hebrew, Arabic, Russian, "ê", emoji...) makes the whole message drop to 70 characters, then 67.
GSM_BASE = set("@£$¥èéùìòÇØøÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿"
               "abcdefghijklmnopqrstuvwxyzäöñüà") | {chr(10), chr(13)}
GSM_EXTENSION = set("^{}[~]|€") | {chr(92), chr(12)}  # count double (escape character)


LRM = chr(0x200E)  # invisible "left-to-right" mark


def numero_dans_texte(numero: str, langue: str) -> str:
    """Readable number to insert into a text message. In Hebrew and Arabic, the "+" of a number otherwise moves to the
    wrong side ("33+ 1 23..."): a left-to-right mark on each side keeps it attached to the number (supported by all
    phones, unlike the more recent Unicode isolates)."""
    from app.langues import DROITE_A_GAUCHE

    lisible = telephones.affiche(numero)
    return f"{LRM}{lisible}{LRM}" if langue in DROITE_A_GAUCHE else lisible


class EnvoiRefuse(ValueError):
    """Reason for the refusal, for the doctor (in the request's language)."""


def segments(texte: str) -> int:
    """Number of text messages billed for this text, as the carriers count them."""
    if all(c in GSM_BASE or c in GSM_EXTENSION for c in texte):
        longueur, seul, morceau = sum(2 if c in GSM_EXTENSION else 1 for c in texte), 160, 153
    else:
        longueur, seul, morceau = len(texte.encode("utf-16-le")) // 2, 70, 67  # emoji = 2 units
    return 1 if longueur <= seul else -(-longueur // morceau)


def _numero_mobile(patient, doctor) -> str:
    """The patient's international number, if they can receive a text message; otherwise EnvoiRefuse."""
    infos = telephones.decrire(patient.telephone)
    if infos is None:  # empty or old number without a country code
        raise EnvoiRefuse(t("serveur.sms_numero_invalide"))
    genre = phonenumbers.number_type(phonenumbers.parse(patient.telephone, None))
    if genre not in (phonenumbers.PhoneNumberType.MOBILE, phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE):
        raise EnvoiRefuse(t("serveur.sms_numero_fixe"))
    # Only to Israeli mobiles (owner's remark R9; 13.5c: product sold in Israel only, even for an old account left in
    # France).
    if infos["pays"] != "IL":
        raise EnvoiRefuse(t("serveur.sms_hors_pays"))
    return patient.telephone


def envoyes_sur_24_heures(db, doctor_id: int) -> int:
    depuis = datetime.now(UTC) - timedelta(hours=24)
    return db.query(func.count(Message.id)).filter(Message.doctor_id == doctor_id, Message.created_at >= depuis).scalar()


def _transmettre(numero: str, texte: str) -> tuple[str, str | None]:
    """(status, reference at the provider). Simulation: nothing goes out."""
    if get_settings().sms_backend == "simulation":
        return "simule", None
    raise RuntimeError("Text message provider not plugged in")  # impossible: the configuration accepts only "simulation"


def verifier_destinataire(patient, doctor) -> str:
    """Can the patient receive a text message from this doctor? Their number if so; otherwise EnvoiRefuse (consent,
    number, landline, other country)."""
    if not patient.sms_accepte:
        raise EnvoiRefuse(t("serveur.sms_sans_accord"))
    return _numero_mobile(patient, doctor)


def envoyer_sms(db, doctor, patient, texte: str, type_message: str, document_id: int | None = None) -> Message:
    """Checks then sends (or simulates) a text message to the patient; the caller has checked that the patient (and the
    cited document) belongs to the doctor, and commits. Raises EnvoiRefuse with the reason, without saving anything."""
    if type_message not in TYPES:
        raise ValueError(f"Unknown message type: {type_message}")
    numero = verifier_destinataire(patient, doctor)
    texte = (texte or "").strip()
    if not texte:
        raise EnvoiRefuse(t("serveur.sms_vide"))
    nombre = segments(texte)
    if nombre > SEGMENTS_MAX:
        raise EnvoiRefuse(t("serveur.sms_trop_long", max=SEGMENTS_MAX))
    limite = get_settings().sms_max_par_jour
    if envoyes_sur_24_heures(db, doctor.id) >= limite:
        raise EnvoiRefuse(t("serveur.sms_limite", max=limite))
    statut, reference = _transmettre(numero, texte)
    m = Message(doctor_id=doctor.id, patient_id=patient.id, type=type_message, destinataire=numero, texte=texte,
                segments=nombre, statut=statut, reference=reference, document_id=document_id)
    db.add(m)
    db.flush()
    audit.log(db, doctor.id, f"sms_{statut}", "message", m.id)
    return m
