"""Text message reminder 24 h before the appointment (step 11.12, owner's request D5); by e-mail when the text message cannot
go out (step 16.5e2, `courriels_patients.rappeler_rdv`).

Run every hour by Celery beat (`app.worker`, task "envoyer_rappels"); by hand: `python -m app.rappels`. Each run reminds the
appointments that start in the next 24 hours, except those of the next 2 hours (too late to be useful). An appointment is
reminded only once for a given time (`rappel_pour`): moved, it gets a new reminder; cancelled (removed), none. The sending
checks (patient consent, mobile, limit) are those of `sms.envoyer_sms`: a refused reminder is not marked, it will be tried
again the next hour (consent given in the meantime, limit lifted).

Text: warm and professional, in the patient's language (otherwise the doctor's), signed by the doctor, at the PRACTICE's time
(`doctors.fuseau`), with the practice's address and phone, and NO medical information (never the reason).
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

AVANT_MAX = timedelta(hours=24)  # the reminder goes out as soon as the appointment enters the 24 hours
AVANT_MIN = timedelta(hours=2)  # below this, too late: no reminder


def _date(d, langue: str) -> str:
    """"Friday 16 October" in the message's language."""
    jours, mois = t("date.jours", langue).split(","), t("date.mois", langue).split(",")
    return t("sms.date", langue, jour=jours[d.weekday()], numero=d.day, mois=mois[d.month - 1])


def langue_du_patient(patient: Patient, doctor: Doctor) -> str:
    return patient.langue_messages or doctor.langue or LANGUE_DEFAUT


def debut_au_cabinet(rdv: RendezVous, doctor: Doctor) -> datetime:
    """Start of the appointment at the PRACTICE's time (not the server's or the patient's)."""
    return en_utc(rdv.debut).astimezone(ZoneInfo(doctor.fuseau) if doctor.fuseau else FUSEAU)


def date_lisible(d, langue: str) -> str:
    return _date(d, langue)


def quand(debut: datetime, maintenant: datetime, langue: str) -> str:
    """"today" or "tomorrow, Friday 16 October" (reminder: 24 h before at most)."""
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
    """One run: reminders sent (or simulated) and reminders refused (no consent, landline, limit...)."""
    if maintenant is None:
        from app.routers import agenda

        maintenant = agenda.maintenant(UTC)  # replaced in the tests and the demo
    maintenant = en_utc(maintenant)
    candidats = db.scalars(
        select(RendezVous).join(Patient, RendezVous.patient_id == Patient.id).join(Doctor, RendezVous.doctor_id == Doctor.id)
        .where(Patient.archived_at.is_(None), Patient.doctor_id == RendezVous.doctor_id, Doctor.rappels_actifs,
               Doctor.fermeture_demandee_le.is_(None),  # 18.7h: never a reminder in the name of a closed account
               RendezVous.debut > maintenant + AVANT_MIN, RendezVous.debut <= maintenant + AVANT_MAX)
        .order_by(RendezVous.debut).with_for_update(skip_locked=True)).all()  # two simultaneous runs: no duplicate
    bilan = {"envoyes": 0, "par_courriel": 0, "ignores": 0}
    for rdv in candidats:
        if rdv.rappel_pour is not None and en_utc(rdv.rappel_pour) == en_utc(rdv.debut):
            continue  # already reminded for this time
        doctor, patient = db.get(Doctor, rdv.doctor_id), rdv.patient
        try:
            sms.envoyer_sms(db, doctor, patient, texte_rappel(rdv, doctor, patient, maintenant), "rappel_rdv")
        except sms.EnvoiRefuse:
            # 16.5e2: by e-mail only when the text message cannot go out (never two reminders).
            from app import courriels, courriels_patients  # courriels_patients emprunte les textes d'ici

            try:
                envoi = courriels_patients.rappeler_rdv(db, doctor, rdv, maintenant).envoi
            except courriels.EnvoiRefuse:
                envoi = None
            if envoi not in ("envoye", "simule"):  # refused, or failed: tried again the next hour
                bilan["ignores"] += 1
                db.commit()  # a failure stays visible in "Sent"
                continue
            bilan["par_courriel"] += 1
        rdv.rappel_pour = rdv.debut
        bilan["envoyes"] += 1
        db.commit()  # reminder by reminder: an incident in the middle does not send again those already gone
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
