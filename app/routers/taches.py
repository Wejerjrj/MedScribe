"""The doctor's reminders and tasks (step 10.9): "Call Mr Dupont back about his results", Friday.

Entered on the home screen or by Jarvis, linked to a patient or not. The days ("today", "overdue") are those of the time zone
of the doctor's device (`?fuseau=`, like the calendar). A ticked task stays shown, crossed out, until the next day: a click
by mistake can be undone. Those of an archived patient are hidden (like their record).
"""

from datetime import UTC, date
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import audit
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Doctor, Patient, Tache
from app.routers import agenda
from app.routers.agenda import _libelle, _minuit, fuseau_medecin
from app.routers.patients import get_patient_or_404
from app.schemas import TacheFaiteIn, TacheIn, TacheOut
from app.security import current_doctor

router = APIRouter(prefix="/api/taches", tags=["taches"])

AFFICHEES_MAX = 100  # tasks to do returned at most


def tache_out(t: Tache, aujourd_hui: date) -> TacheOut:
    return TacheOut(id=t.id, texte=t.texte, echeance=t.echeance, patient_id=t.patient_id,
                    patient=f"{t.patient.prenom} {t.patient.nom.upper()}" if t.patient else None,
                    faite=t.faite_le is not None, en_retard=t.faite_le is None and t.echeance < aujourd_hui,
                    libelle=_libelle(t.echeance, aujourd_hui))


def visibles(doctor_id: int):
    """The doctor's tasks; those of an archived patient are hidden."""
    return (select(Tache).outerjoin(Patient, Tache.patient_id == Patient.id)
            .where(Tache.doctor_id == doctor_id, or_(Tache.patient_id.is_(None), Patient.archived_at.is_(None))))


def a_faire(db: Session, doctor_id: int, jusqu_au: date | None = None) -> list[Tache]:
    """Tasks not done yet (overdue included), the nearest due date first."""
    requete = visibles(doctor_id).where(Tache.faite_le.is_(None))
    if jusqu_au is not None:
        requete = requete.where(Tache.echeance <= jusqu_au)
    return list(db.scalars(requete.order_by(Tache.echeance, Tache.id).limit(AFFICHEES_MAX)))


def nouvelle_tache(db: Session, doctor_id: int, body: TacheIn) -> Tache:
    """Creates the task (the possible patient has already been checked by the caller); the log is up to the caller."""
    t = Tache(doctor_id=doctor_id, patient_id=body.patient_id, texte=body.texte, echeance=body.echeance)
    db.add(t)
    db.flush()
    return t


def cocher(t: Tache, faite: bool) -> None:
    t.faite_le = agenda.maintenant(UTC) if faite else None


def _tache_ou_404(db: Session, doctor: Doctor, tid: int) -> Tache:
    t = db.scalar(visibles(doctor.id).where(Tache.id == tid))
    if t is None:
        raise ErreurApi(404, "serveur.tache_introuvable")
    return t


@router.get("", response_model=list[TacheOut])
def lister(fuseau: ZoneInfo = Depends(fuseau_medecin), db: Session = Depends(get_db),
           doctor: Doctor = Depends(current_doctor)):
    """Home: the tasks to do, then those ticked today (crossed out)."""
    aujourd_hui = agenda.maintenant(fuseau).date()
    faites = db.scalars(visibles(doctor.id).where(Tache.faite_le >= _minuit(aujourd_hui, fuseau))
                        .order_by(Tache.faite_le))
    return [tache_out(t, aujourd_hui) for t in [*a_faire(db, doctor.id), *faites]]


@router.post("", status_code=201, response_model=TacheOut)
def creer(body: TacheIn, fuseau: ZoneInfo = Depends(fuseau_medecin), db: Session = Depends(get_db),
          doctor: Doctor = Depends(current_doctor)):
    if body.patient_id is not None:
        get_patient_or_404(db, doctor, body.patient_id)  # patient of THIS doctor, not archived
    t = nouvelle_tache(db, doctor.id, body)
    audit.log(db, doctor.id, "tache_create", "tache", t.id)
    db.commit()
    return tache_out(t, agenda.maintenant(fuseau).date())


@router.patch("/{tid}", response_model=TacheOut)
def modifier(tid: int, body: TacheFaiteIn, fuseau: ZoneInfo = Depends(fuseau_medecin), db: Session = Depends(get_db),
             doctor: Doctor = Depends(current_doctor)):
    t = _tache_ou_404(db, doctor, tid)
    cocher(t, body.faite)
    audit.log(db, doctor.id, "tache_update", "tache", t.id)
    db.commit()
    return tache_out(t, agenda.maintenant(fuseau).date())


@router.delete("/{tid}", status_code=204)
def supprimer(tid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    t = _tache_ou_404(db, doctor, tid)
    db.delete(t)
    audit.log(db, doctor.id, "tache_delete", "tache", tid)
    db.commit()
    return Response(status_code=204)
