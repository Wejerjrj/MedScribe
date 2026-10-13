from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Optional
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Consultation, Doctor
from app.security import current_doctor
from app.llm import executer_commande_copilot

router = APIRouter(prefix="/api/copilot", tags=["copilot"])

class ChatMessage(BaseModel):
    role: str
    content: str

class CopilotRequest(BaseModel):
    consultation_id: Optional[int] = 0  
    patient_id: Optional[int] = None   # ✨ NOUVEAU : le serveur écoute l'ID du patient
    message: str
    history: List[ChatMessage] = []
    antecedents: str = ""
    symptomes: str = ""
    image: Optional[str] = None

@router.post("/chat")
def chat_with_copilot(
    req: CopilotRequest,
    db: Session = Depends(get_db),
    doctor: Doctor = Depends(current_doctor)
):
    try:
        # ✨ NOUVEAU : On utilise directement le patient_id envoyé par le frontend
        patient_id = req.patient_id
        
        # 1. Sécurité (rétrocompatibilité) : si on n'a que le consultation_id
        if not patient_id and req.consultation_id and req.consultation_id > 0:
            current_consultation = db.get(Consultation, req.consultation_id)
            if not current_consultation or current_consultation.patient.doctor_id != doctor.id:
                raise HTTPException(status_code=404, detail="Consultation introuvable ou accès refusé.")
            patient_id = current_consultation.patient_id

        # 2. Envoi de l'ordre à l'Agent IA
        # On lui passe "db" et "doctor.id" pour qu'il puisse fouiller la base de données PostgreSQL !
        resultat = executer_commande_copilot(
            message_medecin=req.message,
            db=db,                    # La clé d'accès à la base de données
            doctor_id=doctor.id,      # Pour chercher UNIQUEMENT les patients de CE docteur
            patient_id=patient_id,    # Peut être None en mode global, ou l'ID exact du patient
            historique=req.history,
            antecedents=req.antecedents,
            symptomes=req.symptomes,
            image_b64=req.image
        )
        
        return resultat
        
    except Exception as e:
        import traceback
        traceback.print_exc() # Pratique pour voir l'erreur exacte dans les logs Docker
        raise HTTPException(status_code=500, detail=str(e))