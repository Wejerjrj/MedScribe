"""Fichiers du dossier patient (étape 11.3) : liste et téléchargement, réservés au médecin du patient.

Un fichier d'un autre médecin, d'un patient archivé ou inexistant donne le même 404. Chaque téléchargement est
journalisé (sans nom ni contenu). L'enregistrement passe par `app.fichiers.enregistrer` (consentement, documents).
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
    return get_patient_or_404(db, doctor, patient_id).fichiers  # du plus récent au plus ancien


@router.get("/fichiers/{fichier_id}")
def telecharger(fichier_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    f = db.get(Fichier, fichier_id)
    if f is None or f.doctor_id != doctor.id:
        raise ErreurApi(404, "serveur.fichier_introuvable")
    try:
        get_patient_or_404(db, doctor, f.patient_id)  # patient archivé : ses fichiers sont masqués avec lui
    except HTTPException:
        raise ErreurApi(404, "serveur.fichier_introuvable") from None
    return reponse_fichier(db, doctor, f)


def reponse_fichier(db: Session, doctor: Doctor, f: Fichier) -> Response:
    """Le fichier, lecture journalisée (sans nom ni contenu). Partagé avec l'espace « Archives » (étape 12.13)."""
    audit.log(db, doctor.id, "fichier_lecture", "fichier", f.id)
    db.commit()
    # Nom encodé (RFC 5987) : accents et guillemets ne peuvent pas casser l'en-tête.
    return Response(f.contenu, media_type=f.type_mime,
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(f.nom)}"})
