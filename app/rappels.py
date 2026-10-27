"""Rappel par SMS 24 h avant le rendez-vous (étape 11.12, demande D5 du propriétaire) ; par e-mail quand le SMS ne peut
pas partir (étape 16.5e2, `courriels_patients.rappeler_rdv`).

Lancé toutes les heures par Celery beat (`app.worker`, tâche « envoyer_rappels ») ; à la main : `python -m app.rappels`.
Chaque passage rappelle les rendez-vous qui commencent dans les prochaines 24 heures, sauf ceux des 2 prochaines
heures (trop tard pour être utile). Un rendez-vous n'est rappelé qu'une fois pour un horaire donné (`rappel_pour`) :
déplacé, il reçoit un nouveau rappel ; annulé (supprimé), aucun. Les contrôles d'envoi (accord du patient, portable,
limite) sont ceux de `sms.envoyer_sms` : un rappel refusé n'est pas marqué, il sera retenté à l'heure suivante (accord
donné entre-temps, limite levée).

Texte : chaleureux et professionnel, dans la langue du patient (sinon celle du médecin), signé du médecin, à l'heure du
CABINET (`doctors.fuseau`), avec l'adresse et le téléphone du cabinet, et AUCUNE information médicale (jamais le motif).
"""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app import sms
from app.config import FUSEAU
from app.database import en_utc
from app.i18n import t
from app.langues import LANGUE_DEFAUT
from app.models import Doctor, Patient, RendezVous

log = logging.getLogger("medscribe.rappels")

AVANT_MAX = timedelta(hours=24)  # le rappel part dès que le rendez-vous entre dans les 24 heures
AVANT_MIN = timedelta(hours=2)  # en deçà, trop tard : pas de rappel


def _date(d, langue: str) -> str:
    """« vendredi 16 octobre » dans la langue du message."""
    jours, mois = t("date.jours", langue).split(","), t("date.mois", langue).split(",")
    return t("sms.date", langue, jour=jours[d.weekday()], numero=d.day, mois=mois[d.month - 1])


def langue_du_patient(patient: Patient, doctor: Doctor) -> str:
    return patient.langue_messages or doctor.langue or LANGUE_DEFAUT


def debut_au_cabinet(rdv: RendezVous, doctor: Doctor) -> datetime:
    """Début du rendez-vous à l'heure du CABINET (pas celle du serveur ni du patient)."""
    return en_utc(rdv.debut).astimezone(ZoneInfo(doctor.fuseau) if doctor.fuseau else FUSEAU)


def date_lisible(d, langue: str) -> str:
    return _date(d, langue)


def quand(debut: datetime, maintenant: datetime, langue: str) -> str:
    """« aujourd'hui » ou « demain, vendredi 16 octobre » (rappel : 24 h avant au plus)."""
    if debut.date() == maintenant.astimezone(debut.tzinfo).date():
        return t("sms.aujourdhui", langue)
    return t("sms.demain", langue, date=_date(debut, langue))


def lieu(doctor: Doctor, langue: str) -> str:
    """« , 12 rue Rothschild, 6688101 Tel-Aviv » (virgule arabe en arabe) ; vide sans adresse."""
    ville = " ".join(x for x in (doctor.code_postal, doctor.ville) if x)
    adresse = ", ".join(x for x in (doctor.adresse_cabinet, ville) if x)
    return (("، " if langue == "ar" else ", ") + adresse) if adresse else ""


def texte_rappel(rdv: RendezVous, doctor: Doctor, patient: Patient, maintenant: datetime) -> str:
    langue = langue_du_patient(patient, doctor)
    debut = debut_au_cabinet(rdv, doctor)
    contact = " " + t("sms.rappel_contact", langue, telephone=sms.numero_dans_texte(doctor.telephone, langue)) \
        if doctor.telephone else ""
    return t("sms.rappel", langue, prenom=patient.prenom, quand=quand(debut, maintenant, langue),
             heure=f"{debut:%H:%M}", medecin=t("medecin.titre", langue, nom=doctor.full_name),
             lieu=lieu(doctor, langue), contact=contact)


def envoyer_rappels(db, maintenant: datetime | None = None) -> dict:
    """Un passage : rappels envoyés (ou simulés) et rappels refusés (sans accord, fixe, limite...)."""
    if maintenant is None:
        from app.routers import agenda

        maintenant = agenda.maintenant(UTC)  # remplacée dans les tests et la démo
    maintenant = en_utc(maintenant)
    candidats = db.scalars(
        select(RendezVous).join(Patient, RendezVous.patient_id == Patient.id).join(Doctor, RendezVous.doctor_id == Doctor.id)
        .where(Patient.archived_at.is_(None), Patient.doctor_id == RendezVous.doctor_id, Doctor.rappels_actifs,
               Doctor.fermeture_demandee_le.is_(None),  # 18.7h : jamais de rappel au nom d'un compte fermé
               RendezVous.debut > maintenant + AVANT_MIN, RendezVous.debut <= maintenant + AVANT_MAX)
        .order_by(RendezVous.debut).with_for_update(skip_locked=True)).all()  # deux passages simultanés : pas de doublon
    bilan = {"envoyes": 0, "par_courriel": 0, "ignores": 0}
    for rdv in candidats:
        if rdv.rappel_pour is not None and en_utc(rdv.rappel_pour) == en_utc(rdv.debut):
            continue  # déjà rappelé pour cet horaire
        doctor, patient = db.get(Doctor, rdv.doctor_id), rdv.patient
        try:
            sms.envoyer_sms(db, doctor, patient, texte_rappel(rdv, doctor, patient, maintenant), "rappel_rdv")
        except sms.EnvoiRefuse:
            # 16.5e2 : par e-mail seulement quand le SMS ne peut pas partir (jamais deux rappels).
            from app import courriels, courriels_patients  # courriels_patients emprunte les textes d'ici

            try:
                envoi = courriels_patients.rappeler_rdv(db, doctor, rdv, maintenant).envoi
            except courriels.EnvoiRefuse:
                envoi = None
            if envoi not in ("envoye", "simule"):  # refusé, ou en échec : retenté à l'heure suivante
                bilan["ignores"] += 1
                db.commit()  # un échec reste visible dans « Envoyés »
                continue
            bilan["par_courriel"] += 1
        rdv.rappel_pour = rdv.debut
        bilan["envoyes"] += 1
        db.commit()  # rappel par rappel : un incident au milieu ne fait pas renvoyer ceux déjà partis
    db.commit()
    log.info("Rappels de rendez-vous : %(envoyes)d envoyé(s) dont %(par_courriel)d par e-mail, %(ignores)d ignoré(s)",
             bilan)
    return bilan


def main() -> None:
    from app.database import SessionLocal

    with SessionLocal() as db:
        print(envoyer_rappels(db))


if __name__ == "__main__":
    main()
