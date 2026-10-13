from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, Doctor
from app.schemas import AuditOut, DoctorOut, RegisterIn, TokenOut
from app.security import create_token, current_doctor, hash_password, login_limiter, verify_password

router = APIRouter(prefix="/api", tags=["auth"])

_DUMMY_HASH = hash_password("dummy-password-for-timing")


@router.post("/auth/register", status_code=201, response_model=DoctorOut, dependencies=[Depends(login_limiter)])
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if not get_settings().allow_registration:
        raise HTTPException(403, "Les inscriptions sont fermées.")
    email = body.email.lower()
    if db.scalar(select(Doctor).where(Doctor.email == email)):
        raise HTTPException(409, "Un compte existe déjà avec cet e-mail.")
    doctor = Doctor(email=email, password_hash=hash_password(body.password), full_name=body.full_name,
                    specialty=body.specialty, rpps=body.rpps)
    db.add(doctor)
    try:
        db.flush()
        audit.log(db, doctor.id, "register", "auth", doctor.id)
        db.commit()
    except IntegrityError:  # deux inscriptions simultanées avec le même e-mail : la contrainte UNIQUE tranche
        db.rollback()
        raise HTTPException(409, "Un compte existe déjà avec cet e-mail.") from None
    return doctor


# Même message dans tous les cas d'échec : un attaquant ne doit pas pouvoir deviner quels e-mails ont un compte,
# ni lesquels sont verrouillés.
ECHEC_CONNEXION = "E-mail ou mot de passe incorrect, ou compte temporairement verrouillé après trop d'essais."


def _verrouille(doctor: Doctor, maintenant: datetime) -> bool:
    if doctor.locked_until is None:
        return False
    fin = doctor.locked_until if doctor.locked_until.tzinfo else doctor.locked_until.replace(tzinfo=UTC)  # SQLite
    return maintenant < fin


@router.post("/auth/login", response_model=TokenOut, dependencies=[Depends(login_limiter)])
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    s = get_settings()
    maintenant = datetime.now(UTC)
    doctor = db.scalar(select(Doctor).where(Doctor.email == form.username.lower()))
    # Le mot de passe est toujours vérifié (même compte inconnu ou verrouillé) : temps de réponse identique.
    ok = verify_password(form.password, doctor.password_hash if doctor else _DUMMY_HASH)

    if doctor is not None and _verrouille(doctor, maintenant):
        # Pendant le verrouillage, même le bon mot de passe est refusé (sinon l'attaquant n'aurait qu'à continuer).
        audit.log(db, doctor.id, "login_refused_locked", "auth", doctor.id)
        db.commit()
        raise HTTPException(401, ECHEC_CONNEXION)

    if not doctor or not ok:
        if doctor is not None:
            doctor.failed_logins = (doctor.failed_logins or 0) + 1
            if doctor.failed_logins >= s.login_max_attempts:
                doctor.locked_until = maintenant + timedelta(minutes=s.login_lock_minutes)
                doctor.failed_logins = 0
                audit.log(db, doctor.id, "account_locked", "auth", doctor.id)
        # Le médecin voit dans son journal les tentatives échouées sur son compte.
        audit.log(db, doctor.id if doctor else None, "login_failed", "auth")
        db.commit()
        raise HTTPException(401, ECHEC_CONNEXION)

    doctor.failed_logins, doctor.locked_until = 0, None
    audit.log(db, doctor.id, "login", "auth", doctor.id)
    db.commit()
    return TokenOut(access_token=create_token(doctor.id))


@router.get("/auth/me", response_model=DoctorOut)
def me(doctor: Doctor = Depends(current_doctor)):
    return doctor


@router.get("/audit", response_model=list[AuditOut])
def my_audit(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db),
             doctor: Doctor = Depends(current_doctor)):
    q = select(AuditLog).where(AuditLog.doctor_id == doctor.id).order_by(AuditLog.id.desc()).limit(limit)
    return db.scalars(q).all()

