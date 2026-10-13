import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm import executer_commande_copilot, identite_patient
from app.models import Consultation, Doctor
from app.routers.patients import get_patient_or_404
from app.security import RateLimiter, current_doctor

log = logging.getLogger("medscribe.copilot")
router = APIRouter(prefix="/api/copilot", tags=["copilot"])

# Chaque message coûte au moins un appel à Claude : plafond par IP pour qu'un script ne vide pas le crédit API.
copilot_limiter = RateLimiter(30, 60)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]  # le navigateur ne peut pas se faire passer pour le système
    content: str = Field(max_length=8000)


class CopilotRequest(BaseModel):
    """Seul ce que le médecin dit vient du navigateur. Le dossier du patient (antécédents, allergies) est relu en base :
    une donnée de sécurité ne doit jamais dépendre de ce que le navigateur envoie."""

    consultation_id: int | None = 0
    patient_id: int | None = None  # patient affiché à l'écran ; vérifié : il doit appartenir au médecin
    message: str = Field(max_length=4000)
    history: list[ChatMessage] = Field(default=[], max_length=40)
    image: str | None = Field(default=None, max_length=7_000_000)  # environ 5 Mo une fois encodée en base64


@router.post("/chat", dependencies=[Depends(copilot_limiter)])
def chat_with_copilot(req: CopilotRequest, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    patient = None
    if req.patient_id:
        patient = get_patient_or_404(db, doctor, req.patient_id)
    elif req.consultation_id:
        c = db.get(Consultation, req.consultation_id)
        if c is None or c.patient.doctor_id != doctor.id or c.archived_at or c.patient.archived_at:
            raise HTTPException(404, "Consultation introuvable.")
        patient = c.patient

    try:
        return executer_commande_copilot(
            message_medecin=req.message,
            db=db,
            doctor_id=doctor.id,  # Jarvis ne cherche et n'écrit que dans les dossiers de CE médecin
            patient_id=patient.id if patient else None,
            historique=req.history,
            antecedents=(patient.antecedents or "") if patient else "",
            image_b64=req.image,
            preferences=doctor.prompt_personnalise,  # style des réponses et des courriers
            medecin=doctor,  # « Je soussigné(e), Docteur ... » : documents remplis avec son profil
            identite=identite_patient(patient) if patient else "",
        )
    except Exception:
        # Le détail technique reste dans les logs du serveur, jamais dans la réponse au navigateur.
        log.exception("Erreur inattendue de Jarvis.")
        db.rollback()
        raise HTTPException(500, "Jarvis a rencontré une erreur inattendue. Réessayez.") from None
