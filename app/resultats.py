"""Message to the patient after results (step 11.13, owner's request D4).

The DOCTOR says whether the results are "good" or "to review"; never Jarvis or the server. The text comes from fixed
templates (dictionaries `sms.resultats_*`, in the patient's language), with the owner's words:
- good: "Hello Jean, your blood test results are good. <doctor's advice> Kind regards, Dr X."
- to review, without worrying them: "Hello Jean, we have received your thyroid test results. Dr X would like <doctor's
  advice>. You can reach the practice at … Kind regards."
Only the test and the advice are inserted: no value, no diagnosis has a place for it. The doctor rereads and can change the
preview; sending goes through `sms.envoyer_sms`, on their click only.
"""

from app import sms
from app.i18n import t
from app.langues import LANGUE_DEFAUT

APPRECIATIONS = ("bons", "a_revoir")


def langue_du_patient(patient, doctor) -> str:
    return patient.langue_messages or doctor.langue or LANGUE_DEFAUT


def rediger(patient, doctor, examen: str, appreciation: str, conseil: str) -> str:
    """Text of the message, ready to reread. `conseil`: for "good", a sentence; for "to review", what follows "the doctor
    would like …" ("to see you again this week")."""
    if appreciation not in APPRECIATIONS:
        raise ValueError(f"Appréciation inconnue : {appreciation}")
    langue = langue_du_patient(patient, doctor)
    examen = examen.strip().rstrip(".")
    conseil = (conseil or "").strip()
    medecin = t("medecin.titre", langue, nom=doctor.full_name)
    if appreciation == "bons":
        suite = f" {conseil if conseil.endswith(('.', '!', '?')) else conseil + '.'}" if conseil else ""
        return t("sms.resultats_bons", langue, prenom=patient.prenom, examen=examen, conseil=suite, medecin=medecin)
    contact = " " + t("sms.resultats_contact", langue, telephone=sms.numero_dans_texte(doctor.telephone, langue)) \
        if doctor.telephone else ""
    return t("sms.resultats_a_revoir", langue, prenom=patient.prenom, examen=examen, conseil=conseil.rstrip(". "),
             medecin=medecin, contact=contact)
