"""PDF d'une consultation validée remis au patient par un LIEN SÉCURISÉ (étape 16.5e3, choix du propriétaire du 25/10 ;
étude : docs/etude_messagerie.md §4).

- Le PDF n'est JAMAIS joint à l'e-mail (une boîte e-mail n'est pas un coffre) : l'e-mail, sans aucune information
  médicale, porte un lien unique `APP_BASE_URL/document/<jeton>` ; la page publique demande le ת״ז du patient.
- Jeton : 32 octets aléatoires (256 bits), gardé seulement HACHÉ (SHA-256) dans `liens_documents` ; l'e-mail gardé dans
  « Envoyés » montre le lien masqué. Ni le jeton ni le PDF n'entrent dans un journal (`journaux.masquer_jetons`).
- Valable `LIEN_DOCUMENT_JOURS` (14), `LIEN_DOCUMENT_ESSAIS` (5) numéros faux puis bloqué pour toujours ; révocable par
  le médecin ; fermé aussi si la consultation ou le patient est archivé ; un e-mail en échec révoque son lien.
- Chaque ouverture, chaque échec, le blocage et la révocation : une ligne du journal des accès (sans contenu).
- Le PDF est refait à chaque ouverture depuis la consultation (version validée en cours, corrections comprises)."""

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

JETON_RE = re.compile(r"[A-Za-z0-9_-]{40,60}")  # secrets.token_urlsafe(32) : 43 caractères
MASQUE = "•••"


def etat(lien: LienDocument, maintenant: datetime | None = None) -> str:
    """« valide » | « revoque » | « bloque » | « expire ». Une consultation (ou un patient) archivé, ou une consultation
    qui n'est plus validée, ferme le lien comme une révocation."""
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
    """Le lien de ce jeton, ou None (jeton mal formé ou inconnu : même réponse). `verrou` : ligne verrouillée jusqu'au
    commit (deux essais simultanés ne comptent pas pour un)."""
    if not JETON_RE.fullmatch(jeton or ""):
        return None
    requete = select(LienDocument).where(LienDocument.jeton_empreinte == empreinte_jeton(jeton))
    return db.scalars(requete.with_for_update() if verrou else requete).first()


def numero_saisi(saisie: str) -> str | None:
    """« 039-337-423 », « 39337423 » → « 039337423 » ; None si ce n'est pas un numéro (lettres, trop long)."""
    numero = re.sub(r"[\s-]+", "", saisie or "")
    return numero.zfill(9) if re.fullmatch(r"[0-9]{1,9}", numero) else None


def bon_numero(lien: LienDocument, saisie: str) -> bool:
    numero, attendu = numero_saisi(saisie), lien.patient.numero_identite or ""
    return numero is not None and bool(attendu) and hmac.compare_digest(numero, attendu)


def obstacle(db: Session, doctor: Doctor, consultation: Consultation) -> ErreurApi | None:
    """Ce qui empêche d'envoyer ce document au patient, ou None. La même règle sert à l'envoi et à l'écran, qui grise
    le bouton et dit pourquoi AVANT le clic (19.3). Les limites d'envoi par jour restent vérifiées à l'envoi."""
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
    """Crée le lien et l'envoie au patient (le commit est fait par l'appelant, qui a vérifié que la consultation est au
    médecin). EnvoiRefuse / ErreurApi sans rien garder si le patient ne peut pas le recevoir (voir `obstacle`)."""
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
    if envoye.envoi == "echec":  # le patient n'a rien reçu : aucun lien valable ne doit traîner
        lien.revoque_le = maintenant
    audit.log(db, doctor.id, "lien_cree", "lien", lien.id)
    return lien, envoye
