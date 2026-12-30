"""Patient space (step 17.9; rules: app/espace_patient.py).

Doctor's side (logged in): see the state of a patient's space, invite them, close their access, change their link; read their
patients' requests and mark them read / handled.
Patient's side (public): the `/patient/<lien>` page (the same for every link: it reveals nothing), the state of the link,
the code request, the login (ת״ז + code); then, with THEIR session, their record READ-ONLY, their PDFs and documents,
their requests to the doctor. Nothing the patient calls is ever cached (`no-store`)."""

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
# Per IP address, all links together (the link changes from one patient to the next): a patient makes a few attempts; beyond
# this, it is someone searching.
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
    langue: Literal[LANGUES] | None = None  # the language shown by the page; otherwise the patient's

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


# ---------- Doctor ----------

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
    """What Jarvis explained to this patient: the doctor can reread everything (17.9c)."""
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
    """For the home screen: patients' messages to handle (without their text: it is read in the patient's file)."""
    return espace.demandes_ouvertes(db, doctor) if espace.actif() else []


@router.get("/api/espace/resume")
def resume(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """For the home screen badge: how many patient requests are waiting for the doctor."""
    ouvertes = (DemandePatient.doctor_id == doctor.id, DemandePatient.traitee_le.is_(None))
    return {"actif": espace.actif(),
            "demandes_non_lues": db.scalar(select(func.count(DemandePatient.id)).where(
                *ouvertes, DemandePatient.lu_le.is_(None))) or 0,
            "demandes_a_traiter": db.scalar(select(func.count(DemandePatient.id)).where(*ouvertes)) or 0}


# ---------- Patient : avant la connexion (public) ----------

@router.get("/patient/{lien}", include_in_schema=False)
def page(lien: str):
    """The page does not depend on the link: it reads it from the address and asks the API for the state. Off: 404."""
    if not espace.actif():
        raise ErreurApi(404, "serveur.espace_lien_introuvable")
    return FileResponse(PAGE, media_type="text/html", headers=SANS_CACHE)


@router.get("/api/public/patient/{lien}", include_in_schema=False, dependencies=[Depends(etat_limiter)])
def etat_du_lien(lien: str, db: Session = Depends(get_db)):
    acces = espace.acces_du_lien(db, lien)
    # The page takes the practice's colour (like the booking page, 20.4).
    return {**espace.etat_public(db, acces), "couleurs": couleurs_de_la_page(db.get(Doctor, acces.doctor_id))}


@router.post("/api/public/patient/{lien}/code", include_in_schema=False, dependencies=[Depends(public_limiter)])
def demander_code(lien: str, body: CodeIn, db: Session = Depends(get_db)):
    acces = espace.acces_du_lien(db, lien, verrou=True)
    code = espace.demander_code(db, acces, body.canal)
    db.commit()
    reponse = {"envoye": True, "canal": body.canal, "minutes": get_settings().patient_code_minutes}
    if get_settings().demo_mode:  # public demo, fictitious data: no message goes out, the code is shown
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
    """A new token for 30 more minutes, without going beyond 8 h since the original login."""
    origine = espace.lire_session(token)["auth"]
    return {"token": espace.creer_session(acces, origine), "expire_dans": get_settings().patient_session_minutes * 60}


@patient_router.post("/deconnexion")
def deconnexion(acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    """Cuts all of this patient's sessions (on all their devices)."""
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
    """The patient changes nothing: they write to their doctor, who is warned (notification without any content)."""
    d = espace.creer_demande(db, acces, body.genre, body.section, body.texte)
    db.commit()
    push.prevenir(acces.doctor_id, "demande_patient")
    return espace.demande_vue(d)


@patient_router.get("/jarvis")
def jarvis_historique(acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    return [_echange(e) for e in jarvis_patient.echanges_recents(db, acces.patient_id, 50)]


@patient_router.post("/jarvis", status_code=201)
def jarvis(body: JarvisIn, acces: AccesPatient = Depends(espace.acces_courant), db: Session = Depends(get_db)):
    """Jarvis explains their record to the patient (never medical advice, no tools); question and answer are kept."""
    langue = body.langue or rappels.langue_du_patient(acces.patient, db.get(Doctor, acces.doctor_id))
    try:
        echange = jarvis_patient.repondre(db, acces, espace.vue_dossier(db, acces), body.message, langue)
    except LLMError as e:
        raise HTTPException(e.status, str(e)) from None
    db.commit()
    return _echange(echange)


router.include_router(patient_router)
