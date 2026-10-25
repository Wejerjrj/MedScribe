"""E-mails du cabinet aux patients, depuis la boîte MedScribe du médecin (étape 16.5e, docs/etude_messagerie.md §4).

Règles communes (comme les SMS, 11.11) :
- seulement au patient qui a donné son accord aux e-mails (case cochée par le médecin, jamais par Jarvis, datée) ;
- AUCUNE information médicale dans l'e-mail : ni motif, ni diagnostic, ni document (un e-mail n'est pas confidentiel,
  position de l'Autorité de protection de la vie privée du 5/3/2024) ;
- dans la langue du patient (sinon celle du médecin), à l'heure du CABINET ;
- envoi par `courriels.envoyer` (seul point d'envoi : adresse du médecin, limites, historique chiffré, journal).

16.5e2 : confirmation de rendez-vous (le médecin clique dans l'agenda) et rappel 24 h avant (tâche de chaque heure,
`rappels.envoyer_rappels`, seulement quand le SMS ne peut pas partir)."""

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
    """Confirmation demandée par le médecin (le commit est fait par l'appelant, qui a vérifié que le rendez-vous est
    à lui, à venir, avec un patient du cabinet)."""
    return _envoyer_rdv(db, doctor, rdv, "confirmation_rdv", "courriel.rdv_confirmation_sujet",
                        "courriel.rdv_confirmation", automatique=False)


def rappeler_rdv(db: Session, doctor: Doctor, rdv: RendezVous, maintenant: datetime) -> Courriel:
    """Rappel automatique, 24 h avant au plus (« demain, vendredi 16 octobre » ou « aujourd'hui »)."""
    langue = rappels.langue_du_patient(rdv.patient, doctor)
    quand = rappels.quand(rappels.debut_au_cabinet(rdv, doctor), maintenant, langue)
    return _envoyer_rdv(db, doctor, rdv, "rappel_rdv", "courriel.rdv_rappel_sujet", "courriel.rdv_rappel",
                        automatique=True, quand=quand)
