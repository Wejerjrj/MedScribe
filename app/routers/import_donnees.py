"""Import des patients depuis un CSV (étape 16.2b) : aperçu (rien n'est écrit), puis import après confirmation du
médecin (le fichier est renvoyé : le serveur ne garde aucune donnée entre les deux)."""

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.orm import Session

from app import audit, import_cabinet, import_patients
from app.database import get_db
from app.models import Doctor, Patient
from app.routers.patients import _dater_accord_sms
from app.security import RateLimiter, current_doctor

router = APIRouter(prefix="/api/import", tags=["import"])
import_limiter = RateLimiter(10, 60)


def _lire(fichier: UploadFile) -> bytes:
    return fichier.file.read(import_patients.MAX_OCTETS + 1)  # un octet de plus suffit pour refuser le fichier


@router.get("/patients/exemple.csv")
def exemple(doctor: Doctor = Depends(current_doctor)):
    return Response(import_patients.exemple_csv(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="medscribe_exemple_patients.csv"'})


@router.post("/patients/apercu", dependencies=[Depends(import_limiter)])
def apercu(fichier: UploadFile = File(...), db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    return import_patients.apercu(import_patients.analyser(db, doctor.id, _lire(fichier)))


@router.post("/patients", dependencies=[Depends(import_limiter)])
def importer(fichier: UploadFile = File(...), db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    a = import_patients.analyser(db, doctor.id, _lire(fichier))
    for _, saisie in a.importables:
        p = Patient(doctor_id=doctor.id, **saisie.model_dump())
        db.add(p)
        db.flush()
        audit.log(db, doctor.id, "create", "patient", p.id)
        _dater_accord_sms(db, doctor, p, False)
    audit.log(db, doctor.id, "import_patients", "cabinet", doctor.id)
    db.commit()  # tout ou rien
    return {"crees": len(a.importables), "doublons_ignores": len(a.doublons), "invalides": len(a.invalides)}


def _lire_cabinet(fichier: UploadFile) -> bytes:
    return fichier.file.read(import_cabinet.MAX_OCTETS + 1)


@router.post("/cabinet/apercu", dependencies=[Depends(import_limiter)])
def apercu_cabinet(fichier: UploadFile = File(...), db: Session = Depends(get_db),
                   doctor: Doctor = Depends(current_doctor)):
    """Export MedScribe (ZIP ou donnees.json) : ce qui serait importé, sans rien écrire."""
    return import_cabinet.apercu(import_cabinet.analyser(db, doctor.id, _lire_cabinet(fichier)))


@router.post("/cabinet", dependencies=[Depends(import_limiter)])
def importer_cabinet(fichier: UploadFile = File(...), db: Session = Depends(get_db),
                     doctor: Doctor = Depends(current_doctor)):
    a = import_cabinet.analyser(db, doctor.id, _lire_cabinet(fichier))
    resultat = import_cabinet.ecrire(db, doctor.id, a)
    db.commit()  # tout ou rien
    return resultat
