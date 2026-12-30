"""Patient space (step 17.9): the patient reads THEIR record, read-only, on a page of their own.

Decisions of the owner (27/10/2026) and of the night of 28/10: the patient sees what the doctor validated, changes nothing,
is invited by their doctor, logs in with a code received by text message; OFF (`ESPACE_PATIENT=false`) until the lawyer has
answered (the demo turns it on).

17.9a, access (this module):
- `AccesPatient`: one line per invited patient, with `lien` = a random `/patient/<lien>` address (16 characters),
  replaceable. The link opens NOTHING on its own: it takes the patient's Israeli ID AND a 6-digit code sent by text message
  or e-mail to the contact details of the RECORD (never to an address typed by the visitor: no text message to a stranger).
- Code: valid `PATIENT_CODE_MINUTES`, `PATIENT_CODE_ESSAIS` attempts, kept as an HMAC fingerprint (key derived from
  `SECRET_KEY`), only one at a time, `PATIENT_CODES_PAR_HEURE` requests per hour. A wrong ID or a wrong code: the same answer
  (we do not say which). `PATIENT_ECHECS_MAX` wrong attempts since the last login: access is blocked until the doctor invites
  again.
- Session: a JWT token signed with A SEPARATE KEY (derived from `SECRET_KEY`, different from the doctor's token) and marked
  `typ = patient`: a doctor's token opens no patient route, and vice versa. Short (30 min, renewed), 8 h at most since login,
  cut at once through `session_version` (revocation, new link, logout).
- The doctor invites, revokes, changes the link; everything is in the access log, never any content."""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import audit, courriels, courriels_patients, liens, rappels, sms
from app.config import FUSEAU, get_settings
from app.database import en_utc, get_db, pour_requete
from app.i18n import ErreurApi, t
from app.models import AccesPatient, Consultation, DemandePatient, Doctor, Fichier, Patient, RendezVous

LIEN_RE = re.compile(r"[A-Za-z0-9_-]{16}")  # secrets.token_urlsafe(12): 16 characters, 96 bits
CANAUX = ("sms", "email")
FENETRE_CODES = timedelta(hours=1)

oauth2_patient = OAuth2PasswordBearer(tokenUrl="/api/public/patient/connexion", auto_error=False)


class Refus(ErreurApi):
    """Refusal shown to the patient. The caller commits EVEN after a refusal: a wrong attempt counts."""


def maintenant() -> datetime:
    return datetime.now(UTC)


def nouveau_lien() -> str:
    return secrets.token_urlsafe(12)


def actif() -> bool:
    return get_settings().espace_patient_actif


def exiger_actif() -> None:
    if not actif():
        raise ErreurApi(409, "serveur.espace_eteint")


def adresse(lien: str) -> str:
    return f"{get_settings().app_base_url.rstrip('/')}/patient/{lien}"


# ---------- State and contact details ----------

def statut(acces: AccesPatient | None) -> str | None:
    """None (never invited) | "invite" | "actif" | "bloque" | "revoque"."""
    if acces is None:
        return None
    if acces.revoque_le is not None:
        return "revoque"
    if acces.bloque_le is not None:
        return "bloque"
    return "actif" if acces.connexions else "invite"


def raisons(db: Session, doctor: Doctor, patient: Patient) -> dict[str, str | None]:
    """For each channel: None if it is possible, otherwise the key of the text that says why not."""
    if not patient.sms_accepte:
        par_sms = "serveur.sms_sans_accord"
    else:
        try:
            sms._numero_mobile(patient, doctor)
            par_sms = None
        except sms.EnvoiRefuse:
            par_sms = "serveur.sms_numero_invalide"
    try:
        courriels_patients.adresse_du_patient(patient)
        par_email = None if courriels.adresse_de(db, doctor)["adresse"] else "serveur.pas_d_adresse"
    except courriels.EnvoiRefuse as refus:
        par_email = refus.code
    return {"sms": par_sms, "email": par_email}


def masque(canal: str, patient: Patient) -> str:
    """Where the code goes, without saying everything: "•••• 4321" or "j•••@example.com"."""
    if canal == "sms":
        return "•••• " + "".join(c for c in (patient.telephone or "") if c.isdigit())[-4:]
    local, _, domaine = (patient.email or "").partition("@")
    return f"{local[:1]}•••@{domaine}"


def resume(db: Session, doctor: Doctor, patient: Patient) -> dict:
    """What the doctor's screen shows in the patient's record."""
    if not actif():
        return {"actif": False}
    a = patient.acces
    return {"actif": True, "statut": statut(a), "lien": adresse(a.lien) if a else None,
            "invite_le": a.invite_le if a else None, "invite_canal": a.invite_canal if a else None,
            "connexions": a.connexions if a else 0, "derniere_connexion": a.derniere_connexion if a else None,
            "canaux": raisons(db, doctor, patient),
            "demandes_a_traiter": db.scalar(select(func.count(DemandePatient.id)).where(
                DemandePatient.patient_id == patient.id, DemandePatient.traitee_le.is_(None))) or 0}


# ---------- Invitation, revocation, new link (doctor) ----------

def _envoyer_lien(db: Session, doctor: Doctor, patient: Patient, acces: AccesPatient, canal: str) -> None:
    langue = rappels.langue_du_patient(patient, doctor)
    champs = {"prenom": patient.prenom, "medecin": t("medecin.titre", langue, nom=doctor.full_name),
              "lien": adresse(acces.lien)}
    try:
        if canal == "sms":
            sms.envoyer_sms(db, doctor, patient, t("sms.portail_invitation", langue, **champs), "portail")
        else:
            courriels.envoyer(db, doctor, destinataire=courriels_patients.adresse_du_patient(patient), genre="portail",
                              patient_id=patient.id, langue=langue, sujet=t("courriel.portail_sujet", langue, **champs),
                              texte=t("courriel.portail", langue, **champs))
    except sms.EnvoiRefuse:
        raise ErreurApi(409, "serveur.espace_sans_canal") from None
    acces.invite_le, acces.invite_canal = maintenant(), canal


def _preparer(db: Session, doctor: Doctor, patient: Patient, canal: str) -> None:
    exiger_actif()
    if not patient.numero_identite:
        raise ErreurApi(409, "serveur.espace_sans_identite")
    if canal not in CANAUX or raisons(db, doctor, patient)[canal] is not None:
        raise ErreurApi(409, "serveur.espace_sans_canal")


def inviter(db: Session, doctor: Doctor, patient: Patient, canal: str) -> AccesPatient:
    """Creates the access (or reopens it: revoked or blocked) and sends the link. The caller commits. Keeps nothing if the
    link cannot be sent."""
    _preparer(db, doctor, patient, canal)
    acces = patient.acces
    if acces is None:
        acces = AccesPatient(doctor_id=doctor.id, patient_id=patient.id, lien=nouveau_lien())
        db.add(acces)
        patient.acces = acces
    elif acces.revoque_le is not None or acces.bloque_le is not None:
        acces.revoque_le = acces.bloque_le = None
        acces.echecs = 0
        acces.session_version += 1
    db.flush()
    _envoyer_lien(db, doctor, patient, acces, canal)
    audit.log(db, doctor.id, "espace_invitation", "acces_patient", acces.id)
    return acces


def revoquer(db: Session, doctor: Doctor, acces: AccesPatient) -> None:
    if acces.revoque_le is None:
        acces.revoque_le = maintenant()
        acces.session_version += 1
        acces.code_empreinte = None
        audit.log(db, doctor.id, "espace_revoque", "acces_patient", acces.id)


def changer_lien(db: Session, doctor: Doctor, patient: Patient, canal: str | None) -> AccesPatient:
    """Replaces the address (it leaked, or the patient changed phone): the old one dies, the sessions too, the new link
    goes to the patient. Changes nothing if the new link cannot be sent."""
    exiger_actif()
    acces = patient.acces
    if acces is None:
        raise ErreurApi(404, "serveur.espace_lien_introuvable")
    canal = canal or acces.invite_canal or "sms"
    _preparer(db, doctor, patient, canal)
    acces.lien = nouveau_lien()
    acces.session_version += 1
    acces.code_empreinte = None
    _envoyer_lien(db, doctor, patient, acces, canal)
    audit.log(db, doctor.id, "espace_nouveau_lien", "acces_patient", acces.id)
    return acces


# ---------- The patient's page: the link, the code, the login ----------

def acces_du_lien(db: Session, lien: str, verrou: bool = False) -> AccesPatient:
    """The access of this link; 404 if the space is off, or the link is malformed, unknown or that of an archived patient."""
    if not actif() or not LIEN_RE.fullmatch(lien or ""):
        raise ErreurApi(404, "serveur.espace_lien_introuvable")
    requete = select(AccesPatient).where(AccesPatient.lien == lien)
    acces = db.scalars(requete.with_for_update() if verrou else requete).first()
    if acces is None:
        raise ErreurApi(404, "serveur.espace_lien_introuvable")
    return acces


def etat_public(db: Session, acces: AccesPatient) -> dict:
    """What the page shows before login: the doctor, the language, where the code goes. NEVER the patient's name."""
    doctor, patient = db.get(Doctor, acces.doctor_id), acces.patient
    langue = rappels.langue_du_patient(patient, doctor)
    etat = "revoque" if patient.archived_at is not None else (statut(acces) if statut(acces) in ("revoque", "bloque")
                                                              else "ok")
    possibles = raisons(db, doctor, patient)
    return {"etat": etat, "medecin": t("medecin.titre", langue, nom=doctor.full_name), "langue": langue,
            "canaux": [{"canal": c, "masque": masque(c, patient)} for c in CANAUX if possibles[c] is None]
            if etat == "ok" else []}


def _ouvert(acces: AccesPatient) -> None:
    """410 if the access is closed (revoked, blocked, archived patient)."""
    if acces.patient.archived_at is not None or acces.revoque_le is not None:
        raise Refus(410, "serveur.espace_revoque")
    if acces.bloque_le is not None:
        raise Refus(410, "serveur.espace_bloque")


def _cle_code() -> bytes:
    return hashlib.sha256(b"code-espace-patient|" + get_settings().secret_key.encode()).digest()


def _empreinte_code(acces: AccesPatient, code: str) -> str:
    return hmac.new(_cle_code(), f"{acces.id}|{code}".encode(), hashlib.sha256).hexdigest()


def demander_code(db: Session, acces: AccesPatient, canal: str) -> str:
    """Sends a new code (the old one dies) to the record's contact details; returns the code (the demo shows it on
    screen). The caller commits."""
    s = get_settings()
    _ouvert(acces)
    doctor, patient = db.get(Doctor, acces.doctor_id), acces.patient
    if canal not in CANAUX or raisons(db, doctor, patient)[canal] is not None:
        raise ErreurApi(409, "serveur.espace_sans_canal")
    maintenant_ = maintenant()
    if acces.codes_debut is None or en_utc(acces.codes_debut) + FENETRE_CODES <= maintenant_:
        acces.codes_debut, acces.codes_nb = maintenant_, 0
    if acces.codes_nb >= s.patient_codes_par_heure:
        raise Refus(429, "serveur.espace_code_limite")
    code = f"{secrets.randbelow(10**6):06d}"
    langue = rappels.langue_du_patient(patient, doctor)
    champs = {"medecin": t("medecin.titre", langue, nom=doctor.full_name), "minutes": s.patient_code_minutes}
    try:
        if canal == "sms":
            statut_sms, _ = sms._transmettre(sms.verifier_destinataire(patient, doctor),
                                             t("sms.portail_code", langue, code=code, **champs))
            audit.log(db, doctor.id, f"sms_{statut_sms}", "acces_patient", acces.id)
        else:
            courriels.envoyer(db, doctor, destinataire=courriels_patients.adresse_du_patient(patient),
                              genre="code_portail", patient_id=patient.id, langue=langue, automatique=True,
                              sujet=t("courriel.portail_code_sujet", langue, **champs),
                              texte=t("courriel.portail_code", langue, code=code, **champs),
                              texte_garde=t("courriel.portail_code", langue, code="••••••", **champs))
    except sms.EnvoiRefuse:
        raise ErreurApi(409, "serveur.espace_sans_canal") from None
    acces.codes_nb += 1
    acces.code_empreinte, acces.code_canal = _empreinte_code(acces, code), canal
    acces.code_expire_le = maintenant_ + timedelta(minutes=s.patient_code_minutes)
    acces.code_essais = 0
    audit.log(db, doctor.id, "espace_code", "acces_patient", acces.id)
    return code


def verifier_code(db: Session, acces: AccesPatient, numero_identite: str, code: str) -> None:
    """The right Israeli ID AND the right code open the session. The caller commits, EVEN after a refusal."""
    s = get_settings()
    _ouvert(acces)
    maintenant_ = maintenant()
    if (acces.code_empreinte is None or acces.code_expire_le is None or en_utc(acces.code_expire_le) <= maintenant_
            or acces.code_essais >= s.patient_code_essais):
        raise Refus(403, "serveur.espace_code_perdu")
    numero, attendu = liens.numero_saisi(numero_identite), acces.patient.numero_identite or ""
    bon_numero = numero is not None and bool(attendu) and hmac.compare_digest(numero, attendu)
    bon_code = hmac.compare_digest(_empreinte_code(acces, (code or "").strip()), acces.code_empreinte)
    if not (bon_numero and bon_code):  # both are computed first: we do not say which one was wrong
        acces.code_essais += 1
        acces.echecs += 1
        audit.log(db, acces.doctor_id, "espace_echec", "acces_patient", acces.id)
        if acces.echecs >= s.patient_echecs_max:
            acces.bloque_le, acces.code_empreinte = maintenant_, None
            audit.log(db, acces.doctor_id, "espace_bloque", "acces_patient", acces.id)
            raise Refus(410, "serveur.espace_bloque")
        if acces.code_essais >= s.patient_code_essais:
            acces.code_empreinte = None
        raise Refus(403, "serveur.espace_connexion_refusee")
    acces.code_empreinte, acces.code_essais, acces.echecs = None, 0, 0
    acces.derniere_connexion, acces.connexions = maintenant_, acces.connexions + 1
    audit.log(db, acces.doctor_id, "espace_connexion", "acces_patient", acces.id)


# ---------- Session du patient ----------

def cle_session() -> str:
    """Key of the patient's token: derived from SECRET_KEY but DIFFERENT from the doctor's (one token is never valid for
    the other)."""
    return hashlib.sha256(b"session-espace-patient|" + get_settings().secret_key.encode()).hexdigest()


def creer_session(acces: AccesPatient, connexion: int | None = None) -> str:
    """`connexion` = time of the original login (seconds), kept on renewal; None = login right now."""
    s = get_settings()
    quand = maintenant()
    return jwt.encode({"sub": str(acces.id), "typ": "patient", "ver": acces.session_version or 0,
                       "auth": connexion if connexion is not None else int(quand.timestamp()),
                       "exp": quand + timedelta(minutes=s.patient_session_minutes)}, cle_session(), algorithm="HS256")


def lire_session(token: str | None) -> dict:
    """Content of a valid token (signature, lifetime, kind, 8 h since login); ErreurApi 401 otherwise."""
    refus = ErreurApi(401, "serveur.espace_session_invalide", headers={"WWW-Authenticate": "Bearer"})
    try:
        contenu = jwt.decode(token or "", cle_session(), algorithms=["HS256"],
                             options={"require": ["exp", "sub", "ver", "auth", "typ"]})
        if contenu["typ"] != "patient" or int(contenu["sub"]) < 1:
            raise refus
        connexion = datetime.fromtimestamp(int(contenu["auth"]), UTC)
    except (jwt.PyJWTError, KeyError, ValueError, TypeError, OverflowError, OSError):
        raise refus from None
    if maintenant() - connexion > timedelta(hours=get_settings().patient_session_max_heures):
        raise refus
    return contenu


def acces_courant(token: str | None = Depends(oauth2_patient), db: Session = Depends(get_db)) -> AccesPatient:
    """The logged-in patient (token of THEIR session); 404 if the space is off, 401 if the session is over or cut."""
    if not actif():
        raise HTTPException(404)
    contenu = lire_session(token)
    acces = db.get(AccesPatient, int(contenu["sub"]))
    if (acces is None or contenu["ver"] != (acces.session_version or 0) or acces.revoque_le is not None
            or acces.bloque_le is not None or acces.patient.archived_at is not None):
        raise ErreurApi(401, "serveur.espace_session_invalide", headers={"WWW-Authenticate": "Bearer"})
    return acces


# ---------- 17.9b : son dossier, en lecture seule ----------

def numero_masque(numero: str | None) -> str | None:
    """"039337423" → "•••••• 423": the patient knows it, a screen left on a desk does not show it."""
    return f"•••••• {numero[-3:]}" if numero else None


def consultation_visible(db: Session, acces: AccesPatient, cid: int) -> Consultation:
    """A VALIDATED, non-archived consultation of THIS patient; otherwise the same 404 as a non-existent id."""
    c = db.get(Consultation, cid)
    if c is None or c.patient_id != acces.patient_id or c.status != "validated" or c.archived_at is not None:
        raise ErreurApi(404, "serveur.consultation_introuvable")
    return c


def _fichier_montre(f: Fichier) -> bool:
    return f.categorie == "consentement" or (f.categorie == "document" and f.statut == "valide")


def fichier_visible(db: Session, acces: AccesPatient, fid: int) -> Fichier:
    """A file of THIS patient that the doctor validated (document) or signed themselves (consent)."""
    f = db.get(Fichier, fid)
    if f is None or f.patient_id != acces.patient_id or not _fichier_montre(f):
        raise ErreurApi(404, "serveur.fichier_introuvable")
    return f


def _consultation(c: Consultation) -> dict:
    """What the patient reads of a validated consultation (current version, corrections included). NEVER: transcript, AI
    warnings, earlier versions, the model used."""
    cr, od = c.compte_rendu or {}, c.ordonnance or {}
    mesures = cr.get("mesures") or {}
    return {"id": c.id, "date": en_utc(c.validated_at or c.created_at), "motif": cr.get("motif_consultation") or "",
            "symptomes": cr.get("symptomes") or [], "examen_clinique": cr.get("examen_clinique") or [],
            "diagnostic": cr.get("diagnostic_presume") or "", "historique_medical": cr.get("historique_medical"),
            "mesures": {"poids_kg": mesures.get("poids_kg"), "taille_cm": mesures.get("taille_cm")},
            "ordonnance": {"medicaments": [{"nom": m.get("nom", ""), "posologie": m.get("posologie", "")}
                                           for m in od.get("medicaments") or []],
                           "examens_a_realiser": od.get("examens_a_realiser") or [],
                           "recommandations_generales": od.get("recommandations_generales") or ""},
            "complements": [{"date": x.get("date"), "texte": x.get("texte", "")} for x in c.complements or []],
            "modifiee_le": en_utc(c.modifiee_le) if c.modifiee_le else None}


def statut_demande(d: DemandePatient) -> str:
    return "traitee" if d.traitee_le else "lue" if d.lu_le else "envoyee"


def demande_vue(d: DemandePatient) -> dict:
    return {"id": d.id, "genre": d.genre, "section": d.section, "texte": d.texte, "created_at": en_utc(d.created_at),
            "statut": statut_demande(d), "lu_le": d.lu_le, "traitee_le": d.traitee_le}


def demandes_du_patient(db: Session, patient_id: int, limite: int = 100) -> list[DemandePatient]:
    return list(db.scalars(select(DemandePatient).where(DemandePatient.patient_id == patient_id)
                           .order_by(DemandePatient.id.desc()).limit(limite)))


def vue_dossier(db: Session, acces: AccesPatient) -> dict:
    """Everything the patient sees, in one go. An allow-list: a new piece of record information appears for them only if
    it is added HERE."""
    p, doctor = acces.patient, db.get(Doctor, acces.doctor_id)
    consultations = db.scalars(select(Consultation).where(
        Consultation.patient_id == p.id, Consultation.status == "validated", Consultation.archived_at.is_(None))
        .order_by(Consultation.validated_at.desc(), Consultation.id.desc()))
    documents = [f for f in db.scalars(select(Fichier).where(Fichier.patient_id == p.id).order_by(Fichier.id.desc()))
                 if _fichier_montre(f)]
    rdv = db.scalars(select(RendezVous).where(RendezVous.patient_id == p.id,
                                              RendezVous.debut > pour_requete(db, maintenant()))
                     .order_by(RendezVous.debut).limit(20))
    return {
        "patient": {"prenom": p.prenom, "nom": p.nom, "date_naissance": p.date_naissance, "sexe": p.sexe,
                    "telephone": p.telephone, "adresse": p.adresse, "email": p.email,
                    "numero_identite": numero_masque(p.numero_identite), "caisse_maladie": p.caisse_maladie,
                    "allergies": p.allergies, "antecedents": p.antecedents, "traitements_fond": p.traitements_fond,
                    "poids_kg": p.poids_kg, "taille_cm": p.taille_cm, "groupe_sanguin": p.groupe_sanguin,
                    "medecin_traitant": p.medecin_traitant},
        "medecin": {"nom": t("medecin.titre", rappels.langue_du_patient(p, doctor), nom=doctor.full_name),
                    "specialite": doctor.specialty, "telephone": doctor.telephone, "fuseau": doctor.fuseau or str(FUSEAU),
                    "adresse": ", ".join(x for x in (doctor.adresse_cabinet, doctor.ville) if x) or None},
        "consultations": [_consultation(c) for c in consultations],
        "documents": [{"id": f.id, "nom": f.nom, "type_mime": f.type_mime, "taille": f.taille,
                       "created_at": en_utc(f.created_at), "categorie": f.categorie} for f in documents],
        "rendez_vous": [{"id": r.id, "debut": en_utc(r.debut), "duree_minutes": r.duree_minutes} for r in rdv],
        "demandes": [demande_vue(d) for d in demandes_du_patient(db, p.id, 50)],
    }


def demandes_ouvertes(db: Session, doctor: Doctor, limite: int = 30) -> list[dict]:
    """The requests the doctor has not handled yet, from their active patients, newest first (home screen)."""
    lignes = db.execute(select(DemandePatient, Patient).join(Patient, Patient.id == DemandePatient.patient_id).where(
        DemandePatient.doctor_id == doctor.id, DemandePatient.traitee_le.is_(None), Patient.archived_at.is_(None))
        .order_by(DemandePatient.id.desc()).limit(limite))
    return [{"id": d.id, "patient_id": p.id, "patient": f"{p.prenom} {p.nom}", "genre": d.genre, "section": d.section,
             "created_at": en_utc(d.created_at), "lue": d.lu_le is not None} for d, p in lignes]


def creer_demande(db: Session, acces: AccesPatient, genre: str, section: str | None, texte: str) -> DemandePatient:
    """A patient's request to their doctor (the caller commits). Limited: per day, and in total as long as the doctor has
    not handled the earlier ones."""
    s = get_settings()
    depuis = pour_requete(db, maintenant() - timedelta(hours=24))
    du_patient = DemandePatient.patient_id == acces.patient_id
    aujourdhui = db.scalar(select(func.count(DemandePatient.id)).where(du_patient, DemandePatient.created_at > depuis))
    ouvertes = db.scalar(select(func.count(DemandePatient.id)).where(du_patient, DemandePatient.traitee_le.is_(None)))
    if (aujourdhui or 0) >= s.patient_demandes_par_jour or (ouvertes or 0) >= s.patient_demandes_ouvertes_max:
        raise ErreurApi(429, "serveur.espace_demande_limite")
    d = DemandePatient(doctor_id=acces.doctor_id, patient_id=acces.patient_id, genre=genre, section=section, texte=texte)
    db.add(d)
    db.flush()
    audit.log(db, acces.doctor_id, "espace_demande", "demande_patient", d.id)
    return d
