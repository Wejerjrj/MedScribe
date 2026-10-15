"""Message au patient après des résultats (étape 11.13, demande D4 du propriétaire).

Le MÉDECIN dit si les résultats sont « bons » ou « à revoir » ; jamais Jarvis ni le serveur. Le texte vient de modèles
fixes (dictionnaires `sms.resultats_*`, dans la langue du patient), avec les mots du propriétaire :
- bons : « Bonjour Jean, vos résultats de prise de sang sont bons. <conseil du médecin> Bien cordialement, Dr X. »
- à revoir, sans inquiéter : « Bonjour Jean, nous avons bien reçu vos résultats de bilan thyroïdien. Le Dr X aimerait
  <conseil du médecin>. Vous pouvez joindre le cabinet au … Bien cordialement. »
Seuls l'examen et le conseil sont insérés : aucune valeur, aucun diagnostic n'a de place prévue. Le médecin relit et
peut modifier l'aperçu ; l'envoi passe par `sms.envoyer_sms`, à son clic seulement.
"""

from app import sms
from app.i18n import t
from app.langues import LANGUE_DEFAUT

APPRECIATIONS = ("bons", "a_revoir")


def langue_du_patient(patient, doctor) -> str:
    return patient.langue_messages or doctor.langue or LANGUE_DEFAUT


def rediger(patient, doctor, examen: str, appreciation: str, conseil: str) -> str:
    """Texte du message, prêt à relire. `conseil` : pour « bons », une phrase ; pour « à revoir », la suite de « le
    docteur aimerait … » (« vous revoir cette semaine »)."""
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
