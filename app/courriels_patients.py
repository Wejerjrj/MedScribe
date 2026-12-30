"""E-mails from the practice to patients, from the doctor's MedScribe mailbox (step 16.5e, docs/mailbox_study.md §4).

Common rules (like text messages, 11.11):
- only to a patient who has consented to e-mails (box ticked by the doctor, never by Jarvis, dated);
- NO medical information in the e-mail: no reason, no diagnosis, no document (an e-mail is not confidential, position of the
  Privacy Protection Authority of 5/3/2024);
- in the patient's language (otherwise the doctor's), at the PRACTICE's time;
- sent through `courriels.envoyer` (the only sending point: the doctor's address, limits, encrypted history, log).

16.5e2: appointment confirmation (the doctor clicks in the calendar) and a reminder 24 h before (hourly task,
`rappels.envoyer_rappels`, only when the text message cannot be sent)."""

from datetime import datetime

from sqlalchemy.orm import Session

from app import courriels, rappels, sms
from app.courriels import EnvoiRefuse
from app.i18n import t
from app.models import Courriel, Doctor, Patient, RendezVous

__all__ = ["EnvoiRefuse", "adresse_du_patient", "confirmer_rdv", "rappeler_rdv"]


def adresse_du_patient(patient: Patient) -> str:
    """Son adresse, s'il peut recevoir un e-mail du cabinet ; sinon EnvoiRefuse (409)."""
    if not patient.email:
        raise EnvoiRefuse(409, "serveur.courriel_sans_adresse")
    if not patient.email_accepte:
        raise EnvoiRefuse(409, "serveur.courriel_sans_accord")
    return patient.email


def _contact(doctor: Doctor, langue: str) -> str:
    if doctor.telephone:
        return t("courriel.contact_tel", langue, telephone=sms.numero_dans_texte(doctor.telephone, langue))
    return t("courriel.contact", langue)


def _envoyer_rdv(db: Session, doctor: Doctor, rdv: RendezVous, genre: str, cle_sujet: str, cle_texte: str,
                 automatique: bool, **variables) -> Courriel:
    patient = rdv.patient
    adresse = adresse_du_patient(patient)
    langue = rappels.langue_du_patient(patient, doctor)
    debut = rappels.debut_au_cabinet(rdv, doctor)
    champs = {"prenom": patient.prenom, "heure": f"{debut:%H:%M}", "date": rappels.date_lisible(debut, langue),
              "medecin": t("medecin.titre", langue, nom=doctor.full_name), "lieu": rappels.lieu(doctor, langue),
              "contact": _contact(doctor, langue), **variables}
    return courriels.envoyer(db, doctor, destinataire=adresse, genre=genre, patient_id=patient.id, langue=langue,
                             automatique=automatique, sujet=t(cle_sujet, langue, **champs),
                             texte=t(cle_texte, langue, **champs))


def confirmer_rdv(db: Session, doctor: Doctor, rdv: RendezVous) -> Courriel:
    """Confirmation asked for by the doctor (the caller commits, after checking that the appointment is theirs, upcoming,
    with a patient of the practice)."""
    return _envoyer_rdv(db, doctor, rdv, "confirmation_rdv", "courriel.rdv_confirmation_sujet",
                        "courriel.rdv_confirmation", automatique=False)


def rappeler_rdv(db: Session, doctor: Doctor, rdv: RendezVous, maintenant: datetime) -> Courriel:
    """Automatic reminder, at most 24 h before ("tomorrow, Friday 16 October" or "today")."""
    langue = rappels.langue_du_patient(rdv.patient, doctor)
    quand = rappels.quand(rappels.debut_au_cabinet(rdv, doctor), maintenant, langue)
    return _envoyer_rdv(db, doctor, rdv, "rappel_rdv", "courriel.rdv_rappel_sujet", "courriel.rdv_rappel",
                        automatique=True, quand=quand)
