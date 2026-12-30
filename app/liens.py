"""PDF of a validated consultation handed to the patient through a SECURE LINK (step 16.5e3, the owner's choice of 25/10;
study: docs/mailbox_study.md §4).

- The PDF is NEVER attached to the e-mail (a mailbox is not a safe): the e-mail, without any medical information, carries a
  unique link `APP_BASE_URL/document/<token>`; the public page asks for the patient's Israeli ID.
- Token: 32 random bytes (256 bits), kept only HASHED (SHA-256) in `liens_documents`; the e-mail kept in "Sent" shows the
  link masked. Neither the token nor the PDF goes into a log (`journaux.masquer_jetons`).
- Valid `LIEN_DOCUMENT_JOURS` (14), `LIEN_DOCUMENT_ESSAIS` (5) wrong numbers then blocked forever; revocable by the doctor;
  also closed if the consultation or the patient is archived; a failed e-mail revokes its link.
- Each opening, each failure, the blocking and the revocation: a line in the access log (without content).
- The PDF is rebuilt at each opening from the consultation (current validated version, corrections included)."""

import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, courriels, courriels_patients, rappels
from app.config import FUSEAU, get_settings
from app.database import en_utc
from app.i18n import ErreurApi, t
from app.models import Consultation, Courriel, Doctor, LienDocument
from app.security import empreinte_jeton

JETON_RE = re.compile(r"[A-Za-z0-9_-]{40,60}")  # secrets.token_urlsafe(32): 43 characters
MASQUE = "•••"


def etat(lien: LienDocument, maintenant: datetime | None = None) -> str:
    """"valide" | "revoque" | "bloque" | "expire". An archived consultation (or patient), or a consultation that is no
    longer validated, closes the link like a revocation."""
    maintenant = maintenant or datetime.now(UTC)
    c = lien.consultation
    if lien.revoque_le is not None or c is None or c.status != "validated" or c.archived_at is not None \
            or c.patient.archived_at is not None:
        return "revoque"
    if lien.bloque_le is not None:
        return "bloque"
    if en_utc(lien.expire_le) <= maintenant:
        return "expire"
    return "valide"


def trouver(db: Session, jeton: str, verrou: bool = False) -> LienDocument | None:
    """The link of this token, or None (malformed or unknown token: the same answer). `verrou`: row locked until the
    commit (two simultaneous attempts do not count as one)."""
    if not JETON_RE.fullmatch(jeton or ""):
        return None
    requete = select(LienDocument).where(LienDocument.jeton_empreinte == empreinte_jeton(jeton))
    return db.scalars(requete.with_for_update() if verrou else requete).first()


def numero_saisi(saisie: str) -> str | None:
    """"039-337-423", "39337423" → "039337423"; None if it is not a number (letters, too long)."""
    numero = re.sub(r"[\s-]+", "", saisie or "")
    return numero.zfill(9) if re.fullmatch(r"[0-9]{1,9}", numero) else None


def bon_numero(lien: LienDocument, saisie: str) -> bool:
    numero, attendu = numero_saisi(saisie), lien.patient.numero_identite or ""
    return numero is not None and bool(attendu) and hmac.compare_digest(numero, attendu)


def obstacle(db: Session, doctor: Doctor, consultation: Consultation) -> ErreurApi | None:
    """What prevents sending this document to the patient, or None. The same rule is used for sending and for the screen,
    which greys out the button and says why BEFORE the click (19.3). The daily sending limits are still checked when
    sending."""
    if consultation.status != "validated":
        return ErreurApi(409, "serveur.pdf_non_valide")
    try:
        courriels_patients.adresse_du_patient(consultation.patient)
    except courriels.EnvoiRefuse as refus:
        return refus
    if not consultation.patient.numero_identite:
        return ErreurApi(409, "serveur.lien_sans_identite")
    if courriels.adresse_de(db, doctor)["adresse"] is None:
        return courriels.EnvoiRefuse(409, "serveur.pas_d_adresse")
    return None


def creer_et_envoyer(db: Session, doctor: Doctor, consultation: Consultation, genre: str) -> tuple[LienDocument,
                                                                                                    Courriel]:
    """Creates the link and sends it to the patient (the caller commits, after checking that the consultation belongs to
    the doctor). EnvoiRefuse / ErreurApi without keeping anything if the patient cannot receive it (see `obstacle`)."""
    if (refus := obstacle(db, doctor, consultation)) is not None:
        raise refus
    patient = consultation.patient
    adresse = courriels_patients.adresse_du_patient(patient)
    s = get_settings()
    maintenant = datetime.now(UTC)
    jeton = secrets.token_urlsafe(32)
    lien = LienDocument(doctor_id=doctor.id, patient_id=patient.id, consultation_id=consultation.id, genre=genre,
                        jeton_empreinte=empreinte_jeton(jeton), created_at=maintenant,
                        expire_le=maintenant + timedelta(days=s.lien_document_jours))
    db.add(lien)
    db.flush()
    langue = rappels.langue_du_patient(patient, doctor)
    medecin = t("medecin.titre", langue, nom=doctor.full_name)
    adresse_lien = f"{s.app_base_url.rstrip('/')}/document/"
    champs = {"prenom": patient.prenom, "medecin": medecin, "essais": s.lien_document_essais,
              "date": rappels.date_lisible(lien.expire_le.astimezone(
                  ZoneInfo(doctor.fuseau) if doctor.fuseau else FUSEAU), langue)}
    envoye = courriels.envoyer(
        db, doctor, destinataire=adresse, genre="document", patient_id=patient.id, langue=langue,
        sujet=t("courriel.document_sujet", langue, **champs),
        texte=t("courriel.document", langue, lien=adresse_lien + jeton, **champs),
        texte_garde=t("courriel.document", langue, lien=adresse_lien + MASQUE, **champs))
    lien.courriel_id = envoye.id
    if envoye.envoi == "echec":  # the patient received nothing: no valid link must be left lying around
        lien.revoque_le = maintenant
    audit.log(db, doctor.id, "lien_cree", "lien", lien.id)
    return lien, envoye
