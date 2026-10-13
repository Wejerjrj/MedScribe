from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import audit
from app.database import get_db
from app.models import Doctor, Patient
from app.schemas import ConsultationOut, PatientDetail, PatientIn, PatientOut
from app.security import current_doctor

router = APIRouter(prefix="/api/patients", tags=["patients"])


def _like(q: str) -> str:
    """Motif LIKE sûr : les caractères % et _ saisis par l'utilisateur sont littéraux (sinon « _ » trouverait tout)."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def get_patient_or_404(db: Session, doctor: Doctor, patient_id: int) -> Patient:
    """Un médecin ne peut JAMAIS atteindre le patient d'un autre : même réponse qu'un id inexistant."""
    p = db.get(Patient, patient_id)
    if p is None or p.doctor_id != doctor.id:
        raise HTTPException(404, "Patient introuvable.")
    return p


@router.post("", status_code=201, response_model=PatientOut)
def create_patient(body: PatientIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = Patient(doctor_id=doctor.id, **body.model_dump())
    db.add(p)
    db.flush()
    audit.log(db, doctor.id, "create", "patient", p.id)
    db.commit()
    return p


@router.get("", response_model=list[PatientOut])
def list_patients(q: str = Query("", max_length=100), limit: int = Query(100, ge=1, le=200),
                  offset: int = Query(0, ge=0), db: Session = Depends(get_db),
                  doctor: Doctor = Depends(current_doctor)):
    stmt = select(Patient).where(Patient.doctor_id == doctor.id)
    if q.strip():
        like = _like(q.strip())
        stmt = stmt.where(or_(Patient.nom.ilike(like, escape="\\"), Patient.prenom.ilike(like, escape="\\")))
    return db.scalars(stmt.order_by(Patient.nom, Patient.prenom).limit(limit).offset(offset)).all()


@router.get("/{patient_id}", response_model=PatientDetail)
def read_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = get_patient_or_404(db, doctor, patient_id)
    audit.log(db, doctor.id, "view", "patient", p.id)
    db.commit()
    return PatientDetail(
        **PatientOut.model_validate(p).model_dump(),
        consultations=[
            {"id": c.id, "created_at": c.created_at, "status": c.status, "source": c.source,
             "motif": (c.compte_rendu or {}).get("motif_consultation", "")}
            for c in p.consultations
        ],
    )


@router.get("/{patient_id}/export")
def export_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Portabilité des données (RGPD art. 20) : tout le dossier du patient en JSON."""
    p = get_patient_or_404(db, doctor, patient_id)
    audit.log(db, doctor.id, "export", "patient", p.id)
    db.commit()
    return {
        "patient": PatientOut.model_validate(p).model_dump(mode="json"),
        # Les analyses « processing » / « error » n'ont pas encore de contenu valide : on ne les exporte pas.
        "consultations": [
            ConsultationOut.model_validate(c).model_dump(mode="json")
            for c in p.consultations if c.status in ("draft", "validated")
        ],
    }

@router.put("/{patient_id}", response_model=PatientOut)
def update_patient(patient_id: int, body: PatientIn, db: Session = Depends(get_db),
                   doctor: Doctor = Depends(current_doctor)):
    """Met à jour les informations d'un patient existant (incluant les antécédents)."""
    p = get_patient_or_404(db, doctor, patient_id)
    
    # Met à jour dynamiquement tous les champs envoyés par le frontend
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(p, key, value)
        
    audit.log(db, doctor.id, "update", "patient", p.id)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/{patient_id}", status_code=204)
def delete_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Droit à l'effacement (RGPD art. 17) : supprime le patient et toutes ses consultations."""
    p = get_patient_or_404(db, doctor, patient_id)
    db.delete(p)
    audit.log(db, doctor.id, "delete", "patient", patient_id)
    db.commit()
    return Response(status_code=204)
