"""Espace patient (étape 17.9) : le patient consulte SON dossier en lecture seule, sur une page à lui.

Décisions du propriétaire (27/10/2026) et de la nuit du 28/10 : le patient voit ce que le médecin a validé, ne modifie
rien, est invité par son médecin, se connecte avec un code reçu par SMS ; ÉTEINT (`ESPACE_PATIENT=false`) tant que
l'avocat n'a pas répondu (la démo l'allume).

17.9a, l'accès (ce module) :
- `AccesPatient` : une ligne par patient invité, avec `lien` = adresse `/patient/<lien>` tirée au hasard (16 caractères),
  remplaçable. Le lien n'ouvre RIEN tout seul : il faut le ת״ז du patient ET un code à 6 chiffres envoyé par SMS ou
  e-mail aux coordonnées du DOSSIER (jamais à une adresse tapée par le visiteur : aucun SMS vers un inconnu).
- Code : valable `PATIENT_CODE_MINUTES`, `PATIENT_CODE_ESSAIS` essais, gardé en empreinte HMAC (clé tirée de
  `SECRET_KEY`), un seul à la fois, `PATIENT_CODES_PAR_HEURE` demandes par heure. Un ת״ז faux ou un code faux : la même
  réponse (on ne dit pas lequel). `PATIENT_ECHECS_MAX` essais faux depuis la dernière connexion : l'accès est bloqué
  jusqu'à une nouvelle invitation du médecin.
- Session : jeton JWT signé avec UNE CLÉ À PART (tirée de `SECRET_KEY`, autre du jeton du médecin) et marqué
  `typ = patient` : un jeton de médecin n'ouvre aucune route du patient, ni l'inverse. Courte (30 min, renouvelée),
  8 h au plus depuis la connexion, coupée d'un coup par `session_version` (révocation, nouveau lien, déconnexion).
- Le médecin invite, révoque, change le lien ; tout est au journal des accès, jamais de contenu."""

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

LIEN_RE = re.compile(r"[A-Za-z0-9_-]{16}")  # secrets.token_urlsafe(12) : 16 caractères, 96 bits
CANAUX = ("sms", "email")
FENETRE_CODES = timedelta(hours=1)

oauth2_patient = OAuth2PasswordBearer(tokenUrl="/api/public/patient/connexion", auto_error=False)


class Refus(ErreurApi):
    """Refus montré au patient. Le commit est fait par l'appelant MÊME après un refus : un essai faux compte."""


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


# ---------- État et coordonnées ----------

def statut(acces: AccesPatient | None) -> str | None:
    """None (jamais invité) | « invite » | « actif » | « bloque » | « revoque »."""
    if acces is None:
        return None
    if acces.revoque_le is not None:
        return "revoque"
    if acces.bloque_le is not None:
        return "bloque"
    return "actif" if acces.connexions else "invite"


def raisons(db: Session, doctor: Doctor, patient: Patient) -> dict[str, str | None]:
    """Pour chaque canal : None s'il est possible, sinon la clé du texte qui dit pourquoi pas."""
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
    """Où part le code, sans tout dire : « •••• 4321 » ou « j•••@example.com »."""
    if canal == "sms":
        return "•••• " + "".join(c for c in (patient.telephone or "") if c.isdigit())[-4:]
    local, _, domaine = (patient.email or "").partition("@")
    return f"{local[:1]}•••@{domaine}"


def resume(db: Session, doctor: Doctor, patient: Patient) -> dict:
    """Ce que l'écran du médecin montre dans le dossier du patient."""
    if not actif():
        return {"actif": False}
    a = patient.acces
    return {"actif": True, "statut": statut(a), "lien": adresse(a.lien) if a else None,
            "invite_le": a.invite_le if a else None, "invite_canal": a.invite_canal if a else None,
            "connexions": a.connexions if a else 0, "derniere_connexion": a.derniere_connexion if a else None,
            "canaux": raisons(db, doctor, patient),
            "demandes_a_traiter": db.scalar(select(func.count(DemandePatient.id)).where(
                DemandePatient.patient_id == patient.id, DemandePatient.traitee_le.is_(None))) or 0}


# ---------- Invitation, révocation, nouveau lien (médecin) ----------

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
    """Crée l'accès (ou le rouvre : révoqué ou bloqué) et envoie le lien. Le commit est fait par l'appelant. Sans rien
    garder si le lien ne peut pas partir."""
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
    """Remplace l'adresse (elle a fuité, ou le patient a changé de téléphone) : l'ancienne meurt, les sessions aussi, le
    nouveau lien part chez le patient. Sans rien changer si le nouveau lien ne peut pas partir."""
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


# ---------- Page du patient : le lien, le code, la connexion ----------

def acces_du_lien(db: Session, lien: str, verrou: bool = False) -> AccesPatient:
    """L'accès de ce lien ; 404 si l'espace est éteint, le lien mal formé, inconnu ou celui d'un patient archivé."""
    if not actif() or not LIEN_RE.fullmatch(lien or ""):
        raise ErreurApi(404, "serveur.espace_lien_introuvable")
    requete = select(AccesPatient).where(AccesPatient.lien == lien)
    acces = db.scalars(requete.with_for_update() if verrou else requete).first()
    if acces is None:
        raise ErreurApi(404, "serveur.espace_lien_introuvable")
    return acces


def etat_public(db: Session, acces: AccesPatient) -> dict:
    """Ce que la page montre avant la connexion : le médecin, la langue, où part le code. JAMAIS le nom du patient."""
    doctor, patient = db.get(Doctor, acces.doctor_id), acces.patient
    langue = rappels.langue_du_patient(patient, doctor)
    etat = "revoque" if patient.archived_at is not None else (statut(acces) if statut(acces) in ("revoque", "bloque")
                                                              else "ok")
    possibles = raisons(db, doctor, patient)
    return {"etat": etat, "medecin": t("medecin.titre", langue, nom=doctor.full_name), "langue": langue,
            "canaux": [{"canal": c, "masque": masque(c, patient)} for c in CANAUX if possibles[c] is None]
            if etat == "ok" else []}


def _ouvert(acces: AccesPatient) -> None:
    """410 si l'accès est fermé (révoqué, bloqué, patient archivé)."""
    if acces.patient.archived_at is not None or acces.revoque_le is not None:
        raise Refus(410, "serveur.espace_revoque")
    if acces.bloque_le is not None:
        raise Refus(410, "serveur.espace_bloque")


def _cle_code() -> bytes:
    return hashlib.sha256(b"code-espace-patient|" + get_settings().secret_key.encode()).digest()


def _empreinte_code(acces: AccesPatient, code: str) -> str:
    return hmac.new(_cle_code(), f"{acces.id}|{code}".encode(), hashlib.sha256).hexdigest()


def demander_code(db: Session, acces: AccesPatient, canal: str) -> str:
    """Envoie un nouveau code (l'ancien meurt) aux coordonnées du dossier ; renvoie le code (la démo l'affiche à
    l'écran). Le commit est fait par l'appelant."""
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
    """Le bon ת״ז ET le bon code ouvrent la session. Le commit est fait par l'appelant, MÊME après un refus."""
    s = get_settings()
    _ouvert(acces)
    maintenant_ = maintenant()
    if (acces.code_empreinte is None or acces.code_expire_le is None or en_utc(acces.code_expire_le) <= maintenant_
            or acces.code_essais >= s.patient_code_essais):
        raise Refus(403, "serveur.espace_code_perdu")
    numero, attendu = liens.numero_saisi(numero_identite), acces.patient.numero_identite or ""
    bon_numero = numero is not None and bool(attendu) and hmac.compare_digest(numero, attendu)
    bon_code = hmac.compare_digest(_empreinte_code(acces, (code or "").strip()), acces.code_empreinte)
    if not (bon_numero and bon_code):  # les deux sont calculés d'abord : on ne dit pas lequel était faux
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
    """Clé du jeton du patient : tirée de SECRET_KEY mais DIFFÉRENTE de celle du médecin (un jeton ne vaut jamais pour
    l'autre)."""
    return hashlib.sha256(b"session-espace-patient|" + get_settings().secret_key.encode()).hexdigest()


def creer_session(acces: AccesPatient, connexion: int | None = None) -> str:
    """`connexion` = heure de la connexion d'origine (secondes), gardée au renouvellement ; None = connexion à l'instant."""
    s = get_settings()
    quand = maintenant()
    return jwt.encode({"sub": str(acces.id), "typ": "patient", "ver": acces.session_version or 0,
                       "auth": connexion if connexion is not None else int(quand.timestamp()),
                       "exp": quand + timedelta(minutes=s.patient_session_minutes)}, cle_session(), algorithm="HS256")


def lire_session(token: str | None) -> dict:
    """Contenu d'un jeton valable (signature, durée, sorte, 8 h depuis la connexion) ; ErreurApi 401 sinon."""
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
    """Le patient connecté (jeton de SA session) ; 404 si l'espace est éteint, 401 si la session est finie ou coupée."""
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
    """« 039337423 » → « •••••• 423 » : le patient le connaît, un écran oublié sur un bureau ne le montre pas."""
    return f"•••••• {numero[-3:]}" if numero else None


def consultation_visible(db: Session, acces: AccesPatient, cid: int) -> Consultation:
    """Une consultation VALIDÉE et non archivée de CE patient ; sinon la même 404 qu'un identifiant inexistant."""
    c = db.get(Consultation, cid)
    if c is None or c.patient_id != acces.patient_id or c.status != "validated" or c.archived_at is not None:
        raise ErreurApi(404, "serveur.consultation_introuvable")
    return c


def _fichier_montre(f: Fichier) -> bool:
    return f.categorie == "consentement" or (f.categorie == "document" and f.statut == "valide")


def fichier_visible(db: Session, acces: AccesPatient, fid: int) -> Fichier:
    """Un fichier de CE patient que le médecin a validé (document) ou qu'il a signé lui-même (consentement)."""
    f = db.get(Fichier, fid)
    if f is None or f.patient_id != acces.patient_id or not _fichier_montre(f):
        raise ErreurApi(404, "serveur.fichier_introuvable")
    return f


def _consultation(c: Consultation) -> dict:
    """Ce que le patient lit d'une consultation validée (version en cours, corrections comprises). JAMAIS : transcription,
    alertes de l'IA, anciennes versions, modèle utilisé."""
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
    """Tout ce que le patient voit, d'un seul coup. Liste blanche : une nouvelle information du dossier n'apparaît chez
    lui que si elle est ajoutée ICI."""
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
    """Les demandes que le médecin n'a pas encore traitées, de ses patients actifs, la plus récente d'abord (accueil)."""
    lignes = db.execute(select(DemandePatient, Patient).join(Patient, Patient.id == DemandePatient.patient_id).where(
        DemandePatient.doctor_id == doctor.id, DemandePatient.traitee_le.is_(None), Patient.archived_at.is_(None))
        .order_by(DemandePatient.id.desc()).limit(limite))
    return [{"id": d.id, "patient_id": p.id, "patient": f"{p.prenom} {p.nom}", "genre": d.genre, "section": d.section,
             "created_at": en_utc(d.created_at), "lue": d.lu_le is not None} for d, p in lignes]


def creer_demande(db: Session, acces: AccesPatient, genre: str, section: str | None, texte: str) -> DemandePatient:
    """La demande d'un patient à son médecin (le commit est fait par l'appelant). Limitée : par jour, et en tout tant que
    le médecin n'a pas traité les précédentes."""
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
