"""Messages aux patients par SMS (étape 11.11) : socle des rappels de rendez-vous (11.12) et des messages après des
résultats (11.13).

`envoyer_sms` est le SEUL point d'envoi. Il refuse : patient sans accord (case cochée par le médecin dans le dossier),
numéro absent, ancien numéro sans indicatif (jamais deviné : un SMS au mauvais numéro est une fuite de données de
santé), numéro fixe, numéro d'un autre pays qu'Israël (étapes 12.8, 13.5c), texte vide ou trop long, médecin
au-delà de sa limite sur 24 heures. Chaque message est gardé dans l'historique du patient (texte et numéro chiffrés)
et journalisé sans contenu.

Fournisseur : `SMS_BACKEND=simulation` (seul possible aujourd'hui) enregistre le message sans rien envoyer. Le vrai
fournisseur se branche dans `_transmettre` quand le propriétaire aura ouvert un compte (Brevo recommandé).
"""

from datetime import UTC, datetime, timedelta

import phonenumbers
from sqlalchemy import func

from app import audit, telephones
from app.config import get_settings
from app.i18n import t
from app.models import Message

SEGMENTS_MAX = 6  # au-delà, un message coûte cher et se lit mal sur un téléphone
TYPES = ("rappel_rdv", "resultats", "portail")  # portail : invitation à l'espace patient (17.9)
# Alphabet SMS de base (GSM 03.38) : 160 caractères par SMS, 153 quand le message est découpé. Un seul caractère hors de
# cet alphabet (hébreu, arabe, russe, « ê », emoji...) fait passer tout le message à 70 caractères, puis 67.
GSM_BASE = set("@£$¥èéùìòÇØøÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿"
               "abcdefghijklmnopqrstuvwxyzäöñüà") | {chr(10), chr(13)}
GSM_EXTENSION = set("^{}[~]|€") | {chr(92), chr(12)}  # comptent double (caractère d'échappement)


LRM = chr(0x200E)  # marque invisible « de gauche à droite »


def numero_dans_texte(numero: str, langue: str) -> str:
    """Numéro lisible à insérer dans un SMS. En hébreu et en arabe, le « + » d'un numéro passe sinon du mauvais côté
    (« 33+ 1 23... ») : une marque de gauche à droite de chaque côté le garde collé au numéro (prise en charge par tous
    les téléphones, contrairement aux isolements Unicode plus récents)."""
    from app.langues import DROITE_A_GAUCHE

    lisible = telephones.affiche(numero)
    return f"{LRM}{lisible}{LRM}" if langue in DROITE_A_GAUCHE else lisible


class EnvoiRefuse(ValueError):
    """Raison du refus, pour le médecin (dans la langue de la requête)."""


def segments(texte: str) -> int:
    """Nombre de SMS facturés pour ce texte, comme le comptent les opérateurs."""
    if all(c in GSM_BASE or c in GSM_EXTENSION for c in texte):
        longueur, seul, morceau = sum(2 if c in GSM_EXTENSION else 1 for c in texte), 160, 153
    else:
        longueur, seul, morceau = len(texte.encode("utf-16-le")) // 2, 70, 67  # emoji = 2 unités
    return 1 if longueur <= seul else -(-longueur // morceau)


def _numero_mobile(patient, doctor) -> str:
    """Numéro international du patient, s'il peut recevoir un SMS ; sinon EnvoiRefuse."""
    infos = telephones.decrire(patient.telephone)
    if infos is None:  # vide ou ancien numéro sans indicatif
        raise EnvoiRefuse(t("serveur.sms_numero_invalide"))
    genre = phonenumbers.number_type(phonenumbers.parse(patient.telephone, None))
    if genre not in (phonenumbers.PhoneNumberType.MOBILE, phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE):
        raise EnvoiRefuse(t("serveur.sms_numero_fixe"))
    # Seulement vers les portables israéliens (remarque R9 du propriétaire ; 13.5c : produit vendu en Israël
    # seulement, même pour un ancien compte resté en France).
    if infos["pays"] != "IL":
        raise EnvoiRefuse(t("serveur.sms_hors_pays"))
    return patient.telephone


def envoyes_sur_24_heures(db, doctor_id: int) -> int:
    depuis = datetime.now(UTC) - timedelta(hours=24)
    return db.query(func.count(Message.id)).filter(Message.doctor_id == doctor_id, Message.created_at >= depuis).scalar()


def _transmettre(numero: str, texte: str) -> tuple[str, str | None]:
    """(statut, référence chez le fournisseur). Simulation : rien ne part."""
    if get_settings().sms_backend == "simulation":
        return "simule", None
    raise RuntimeError("Fournisseur SMS non branché")  # impossible : la configuration n'accepte que « simulation »


def verifier_destinataire(patient, doctor) -> str:
    """Le patient peut-il recevoir un SMS de ce médecin ? Son numéro si oui ; sinon EnvoiRefuse (accord, numéro, fixe,
    autre pays)."""
    if not patient.sms_accepte:
        raise EnvoiRefuse(t("serveur.sms_sans_accord"))
    return _numero_mobile(patient, doctor)


def envoyer_sms(db, doctor, patient, texte: str, type_message: str, document_id: int | None = None) -> Message:
    """Contrôle puis envoie (ou simule) un SMS au patient ; l'appelant a vérifié que le patient (et le document cité)
    appartient au médecin, et fait le commit. Lève EnvoiRefuse avec la raison, sans rien enregistrer."""
    if type_message not in TYPES:
        raise ValueError(f"Type de message inconnu : {type_message}")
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
