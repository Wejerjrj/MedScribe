"""Espace patient (étape 17.9 ; règles : app/espace_patient.py).

Côté médecin (connecté) : voir l'état de l'espace d'un patient, l'inviter, fermer son accès, changer son lien ; lire les
demandes de ses patients et les marquer lues / traitées.
Côté patient (public) : la page `/patient/<lien>` (la même pour tous les liens : elle ne révèle rien), l'état du lien,
la demande du code, la connexion (ת״ז + code) ; puis, avec SA session, son dossier en LECTURE SEULE, ses PDF et ses
documents, ses demandes au médecin. Rien de ce que le patient appelle n'est jamais mis en cache (`no-store`)."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import audit, push, rappels
from app import espace_patient as espace
from app.config import get_settings
from app.database import get_db
from app.i18n import ErreurApi
from app.langues import LANGUES
from app.llm import jarvis_patient
from app.llm.client import LLMError
from app.models import AccesPatient, DemandePatient, Doctor
from app.pdf import render_pdf
from app.routers.patients import get_patient_or_404
from app.routers.prise_rdv import couleurs_de_la_page
from app.security import RateLimiter, current_doctor

router = APIRouter(tags=["espace-patient"])
PAGE = Path(__file__).resolve().parent.parent / "static" / "patient.html"
SANS_CACHE = {"Cache-Control": "no-store"}
# Par adresse IP, tous liens confondus (le lien change d'un patient à l'autre) : un patient fait quelques essais ;
# au-delà, c'est quelqu'un qui cherche.
public_limiter = RateLimiter(30, 15 * 60, nom="espace_patient")
etat_limiter = RateLimiter(120, 15 * 60, nom="espace_patient_etat")
session_limiter = RateLimiter(240, 15 * 60, nom="espace_patient_session")


def sans_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


class InvitationIn(BaseModel):
    canal: Literal["sms", "email"] = "sms"


class NouveauLienIn(BaseModel):
    canal: Literal["sms", "email"] | None = None


class CodeIn(BaseModel):
    canal: Literal["sms", "email"] = "sms"


class ConnexionIn(BaseModel):
    numero_identite: str = Field(max_length=30)
    code: str = Field(max_length=12)


class JarvisIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    langue: Literal[LANGUES] | None = None  # la langue affichée par la page ; sinon celle du patient

    @field_validator("message", mode="before")
    @classmethod
    def _sans_blancs(cls, v):
        return v.strip() if isinstance(v, str) else v


class DemandeIn(BaseModel):
    genre: Literal["modification", "question", "autre"] = "modification"
    section: Literal["identite", "dossier", "consultation", "ordonnance", "document", "rendez_vous", "autre"] | None = None
    texte: str = Field(min_length=1, max_length=2000)

    @field_validator("texte", mode="before")
    @classmethod
    def _sans_blancs(cls, v):
        return v.strip() if isinstance(v, str) else v


# ---------- Médecin ----------

@router.get("/api/patients/{pid}/espace")
def etat_espace(pid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    return espace.resume(db, doctor, get_patient_or_404(db, doctor, pid))


@router.post("/api/patients/{pid}/espace/invitation", status_code=201)
def inviter(pid: int, body: InvitationIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    patient = get_patient_or_404(db, doctor, pid)
    espace.inviter(db, doctor, patient, body.canal)
    db.commit()
    return espace.resume(db, doctor, patient)


@router.post("/api/patients/{pid}/espace/revoquer")
def revoquer(pid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    patient = get_patient_or_404(db, doctor, pid)
    espace.exiger_actif()
    if patient.acces is None:
        raise ErreurApi(404, "serveur.espace_lien_introuvable")
    espace.revoquer(db, doctor, patient.acces)
    db.commit()
    return espace.resume(db, doctor, patient)


@router.post("/api/patients/{pid}/espace/nouveau-lien")
def nouveau_lien(pid: int, body: NouveauLienIn | None = None, db: Session = Depends(get_db),
                 doctor: Doctor = Depends(current_doctor)):
    patient = get_patient_or_404(db, doctor, pid)
    espace.changer_lien(db, doctor, patient, body.canal if body else None)
    db.commit()
    return espace.resume(db, doctor, patient)


@router.get("/api/patients/{pid}/espace/demandes")
def demandes_du_patient(pid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    patient = get_patient_or_404(db, doctor, pid)
    return [espace.demande_vue(d) for d in espace.demandes_du_patient(db, patient.id)]


@router.get("/api/patients/{pid}/espace/echanges")
def echanges_du_patient(pid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Ce que Jarvis a expliqué à ce patient : le médecin peut tout relire (17.9c)."""
    patient = get_patient_or_404(db, doctor, pid)
    return [_echange(e) for e in jarvis_patient.echanges_recents(db, patient.id, 200)]


def _echange(e) -> dict:
    return {"id": e.id, "question": e.question, "reponse": e.reponse, "langue": e.langue, "created_at": e.created_at}


def _demande_du_medecin(db: Session, doctor: Doctor, did: int) -> DemandePatient:
    d = db.get(DemandePatient, did)
    if d is None or d.doctor_id != doctor.id:
        raise ErreurApi(404, "serveur.demande_introuvable")
    return d


@router.post("/api/demandes-patient/{did}/lue")
def demande_lue(did: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    d = _demande_du_medecin(db, doctor, did)
    if d.lu_le is None:
        d.lu_le = datetime.now(UTC)
        audit.log(db, doctor.id, "espace_demande_lue", "demande_patient", d.id)
        db.commit()
    return espace.demande_vue(d)


@router.post("/api/demandes-patient/{did}/traitee")
def demande_traitee(did: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    d = _demande_du_medecin(db, doctor, did)
    if d.traitee_le is None:
        d.traitee_le = datetime.now(UTC)
        d.lu_le = d.lu_le or d.traitee_le
        audit.log(db, doctor.id, "espace_demande_traitee", "demande_patient", d.id)
        db.commit()
    return espace.demande_vue(d)


@router.get("/api/espace/demandes")
def demandes_ouvertes(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Pour l'accueil : les messages de patients à traiter (sans leur texte : il se lit dans la fiche du patient)."""
    return espace.demandes_ouvertes(db, doctor) if espace.actif() else []


@router.get("/api/espace/resume")
def resume(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Pour la pastille de l'écran d'accueil : combien de demandes de patients attendent le médecin."""
    ouvertes = (DemandePatient.doctor_id == doctor.id, DemandePatient.traitee_le.is_(None))
    return {"actif": espace.actif(),
            "demandes_non_lues": db.scalar(select(func.count(DemandePatient.id)).where(
                *ouvertes, DemandePatient.lu_le.is_(None))) or 0,
            "demandes_a_traiter": db.scalar(select(func.count(DemandePatient.id)).where(*ouvertes)) or 0}


# ---------- Patient : avant la connexion (public) ----------

@router.get("/patient/{lien}", include_in_schema=False)
def page(lien: str):
    """La page ne dépend pas du lien : elle le lit dans l'adresse et demande l'état à l'API. Éteinte : 404."""
    if not espace.actif():
        raise ErreurApi(404, "serveur.espace_lien_introuvable")
    return FileResponse(PAGE, media_type="text/html", headers=SANS_CACHE)


@router.get("/api/public/patient/{lien}", include_in_schema=False, dependencies=[Depends(etat_limiter)])
def etat_du_lien(lien: str, db: Session = Depends(get_db)):
    acces = espace.acces_du_lien(db, lien)
    # La page prend la couleur du cabinet (comme celle des rendez-vous, 20.4).
    return {**espace.etat_public(db, acces), "couleurs": couleurs_de_la_page(db.get(Doctor, acces.doctor_id))}


@router.post("/api/public/patient/{lien}/code", include_in_schema=False, dependencies=[Depends(public_limiter)])
def demander_code(lien: str, body: CodeIn, db: Session = Depends(get_db)):
    acces = espace.acces_du_lien(db, lien, verrou=True)
    code = espace.demander_code(db, acces, body.canal)
    db.commit()
    reponse = {"envoye": True, "canal": body.canal, "minutes": get_settings().patient_code_minutes}
    if get_settings().demo_mode:  # démo publique, données fictives : aucun message ne part, le code s'affiche
        reponse["code_demo"] = code
    return reponse


@router.post("/api/public/patient/{lien}/connexion", include_in_schema=False, dependencies=[Depends(public_limiter)])
def connexion(lien: str, body: ConnexionIn, db: Session = Depends(get_db)):
    acces = espace.acces_du_lien(db, lien, verrou=True)
    try:
        espace.verifier_code(db, acces, body.numero_identite, body.code)
    except espace.Refus:
        db.commit()  # l'essai faux compte
        raise
    db.commit()
    doctor = db.get(Doctor, acces.doctor_id)
    return {"token": espace.creer_session(acces), "expire_dans": get_settings().patient_session_minutes * 60,
            "langue": rappels.langue_du_patient(acces.patient, doctor), "medecin": espace.etat_public(db, acces)["medecin"]}


# ---------- Patient : avec sa session ----------

patient_router = APIRouter(prefix="/api/patient", tags=["espace-patient"],
                           dependencies=[Depends(session_limiter), Depends(sans_cache)])


@patient_router.get("/moi")
def moi(acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    doctor = db.get(Doctor, acces.doctor_id)
    return {"prenom": acces.patient.prenom, "nom": acces.patient.nom,
            "langue": rappels.langue_du_patient(acces.patient, doctor),
            "medecin": espace.etat_public(db, acces)["medecin"]}


@patient_router.post("/session")
def renouveler(acces: AccesPatient = Depends(espace.acces_courant), token: str | None = Depends(espace.oauth2_patient)):
    """Un jeton neuf pour 30 minutes de plus, sans dépasser les 8 h depuis la connexion d'origine."""
    origine = espace.lire_session(token)["auth"]
    return {"token": espace.creer_session(acces, origine), "expire_dans": get_settings().patient_session_minutes * 60}


@patient_router.post("/deconnexion")
def deconnexion(acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    """Coupe toutes les sessions de ce patient (sur tous ses appareils)."""
    acces.session_version += 1
    audit.log(db, acces.doctor_id, "espace_deconnexion", "acces_patient", acces.id)
    db.commit()
    return {"deconnecte": datetime.now(UTC).isoformat()}


@patient_router.get("/dossier")
def dossier(acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    d = espace.vue_dossier(db, acces)
    audit.log(db, acces.doctor_id, "espace_dossier", "acces_patient", acces.id)
    db.commit()
    return d


@patient_router.get("/consultations/{cid}/pdf")
def pdf(cid: int, kind: Literal["cr", "ordonnance"] = "cr", acces: AccesPatient = Depends(espace.acces_courant),
        db: Session = Depends(get_db)):
    c = espace.consultation_visible(db, acces, cid)
    audit.log(db, acces.doctor_id, "espace_pdf", "consultation", c.id)
    db.commit()
    document = render_pdf(kind, db.get(Doctor, acces.doctor_id), acces.patient, c)
    return Response(document, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{kind}_{c.id}.pdf"', **SANS_CACHE})


@patient_router.get("/fichiers/{fid}")
def fichier(fid: int, acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    f = espace.fichier_visible(db, acces, fid)
    audit.log(db, acces.doctor_id, "espace_fichier", "fichier", f.id)
    db.commit()
    return Response(f.contenu, media_type=f.type_mime,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.nom)}",
                             "X-Content-Type-Options": "nosniff", **SANS_CACHE})


@patient_router.get("/demandes")
def mes_demandes(acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    return [espace.demande_vue(d) for d in espace.demandes_du_patient(db, acces.patient_id, 50)]


@patient_router.post("/demandes", status_code=201)
def faire_une_demande(body: DemandeIn, acces: AccesPatient = Depends(espace.acces_courant),
                      db: Session = Depends(get_db)):
    """Le patient ne modifie rien : il écrit à son médecin, qui est prévenu (notification sans aucun contenu)."""
    d = espace.creer_demande(db, acces, body.genre, body.section, body.texte)
    db.commit()
    push.prevenir(acces.doctor_id, "demande_patient")
    return espace.demande_vue(d)


@patient_router.get("/jarvis")
def jarvis_historique(acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    return [_echange(e) for e in jarvis_patient.echanges_recents(db, acces.patient_id, 50)]


@patient_router.post("/jarvis", status_code=201)
def jarvis(body: JarvisIn, acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    """Jarvis explique son dossier au patient (jamais d'avis médical, aucun outil) ; question et réponse sont gardées."""
    langue = body.langue or rappels.langue_du_patient(acces.patient, db.get(Doctor, acces.doctor_id))
    try:
        echange = jarvis_patient.repondre(db, acces, espace.vue_dossier(db, acces), body.message, langue)
    except LLMError as e:
        raise HTTPException(e.status, str(e)) from None
    db.commit()
    return _echange(echange)


router.include_router(patient_router)
