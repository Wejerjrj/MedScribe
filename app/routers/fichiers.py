"""Files of the patient record (step 11.3): list and download, reserved for the patient's doctor.

A file of another doctor, of an archived patient or non-existent gives the same 404. Every download is logged (without name
or content). Saving goes through `app.fichiers.enregistrer` (consent, documents).
"""

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app import audit
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Doctor, Fichier
from app.routers.patients import get_patient_or_404
from app.schemas import FichierOut
from app.security import current_doctor

router = APIRouter(prefix="/api", tags=["fichiers"])


@router.get("/patients/{patient_id}/fichiers", response_model=list[FichierOut])
def lister(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    return get_patient_or_404(db, doctor, patient_id).fichiers  # from the newest to the oldest


@router.get("/fichiers/{fichier_id}")
def telecharger(fichier_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    f = db.get(Fichier, fichier_id)
    if f is None or f.doctor_id != doctor.id:
        raise ErreurApi(404, "serveur.fichier_introuvable")
    try:
        get_patient_or_404(db, doctor, f.patient_id)  # archived patient: their files are hidden with them
    except HTTPException:
        raise ErreurApi(404, "serveur.fichier_introuvable") from None
    return reponse_fichier(db, doctor, f)


def reponse_fichier(db: Session, doctor: Doctor, f: Fichier) -> Response:
    """The file, read logged (without name or content). Shared with the "Archives" space (step 12.13)."""
    audit.log(db, doctor.id, "fichier_lecture", "fichier", f.id)
    db.commit()
    # Encoded name (RFC 5987): accents and quotes cannot break the header.
    return Response(f.contenu, media_type=f.type_mime,
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(f.nom)}"})
