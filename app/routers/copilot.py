import logging
import os
import tempfile
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import audit, llm
from app.database import get_db
from app.llm import dossier_medical, executer_commande_copilot, identite_patient
from app.models import Consultation, Doctor
from app.pdf import render_document
from app.routers.agenda import fuseau_medecin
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
    fuseau: str | None = Field(default=None, max_length=64)  # fuseau de l'appareil (date du jour, heures des rendez-vous)


@router.post("/chat", dependencies=[Depends(copilot_limiter)])
def chat_with_copilot(req: CopilotRequest, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    fuseau = fuseau_medecin(req.fuseau)  # fuseau inconnu : 422, avant tout appel à Claude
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
            dossier=dossier_medical(patient) if patient else "",  # allergies, antécédents, traitements de fond
            image_b64=req.image,
            preferences=doctor.prompt_personnalise,  # style des réponses et des courriers
            medecin=doctor,  # « Je soussigné(e), Docteur ... » : documents remplis avec son profil
            identite=identite_patient(patient) if patient else "",
            fuseau=fuseau,
        )
    except Exception:
        # Le détail technique reste dans les logs du serveur, jamais dans la réponse au navigateur.
        log.exception("Erreur inattendue de Jarvis.")
        db.rollback()
        raise HTTPException(500, "Jarvis a rencontré une erreur inattendue. Réessayez.") from None


DICTEE_MAX_OCTETS = 5 * 1024 * 1024  # environ 5 minutes de parole en webm : une dictée à Jarvis dure quelques secondes
FORMATS_DICTEE = {".webm", ".ogg", ".mp4", ".m4a", ".wav", ".mp3"}


@router.post("/transcrire", dependencies=[Depends(copilot_limiter)])
def transcrire_dictee(audio: UploadFile = File(...), doctor: Doctor = Depends(current_doctor)):
    """Parler à Jarvis (étape 10.6) : transcription locale (Whisper), puis le texte revient au navigateur, qui
    l'envoie à Jarvis. L'audio est supprimé dès la transcription faite (ou échouée) : rien n'est conservé."""
    ext = os.path.splitext(audio.filename or "")[1].lower()
    if ext not in FORMATS_DICTEE:
        raise HTTPException(415, "Format audio non pris en charge.")
    contenu = audio.file.read(DICTEE_MAX_OCTETS + 1)
    if len(contenu) > DICTEE_MAX_OCTETS:
        raise HTTPException(413, "Dictée trop longue.")
    if not contenu:
        raise HTTPException(400, "Enregistrement vide.")
    fichier = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    try:
        fichier.write(contenu)
        fichier.close()
        texte = llm.transcrire(fichier.name)
    except llm.LLMError as e:
        raise HTTPException(e.status, str(e)) from None
    finally:
        fichier.close()
        if os.path.exists(fichier.name):
            os.remove(fichier.name)
    if not texte.strip():
        raise HTTPException(422, "Je n'ai rien entendu : parlez plus près du micro et réessayez.")
    return {"texte": texte.strip()}


class DocumentIn(BaseModel):
    """Document rédigé par Jarvis, tel que le médecin l'a relu (et éventuellement corrigé) dans le chat."""

    titre: str = Field(min_length=1, max_length=200)
    contenu: str = Field(min_length=1, max_length=20000)
    patient_id: int | None = None  # vérifié : il doit appartenir au médecin


@router.post("/document/pdf")
def document_pdf(body: DocumentIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Certificat ou courrier en PDF (en-tête du cabinet, patient, zone de signature). Rien n'est conservé : seul le
    téléchargement est tracé, sans le contenu."""
    patient = get_patient_or_404(db, doctor, body.patient_id) if body.patient_id else None
    audit.log(db, doctor.id, "pdf_document", "patient", patient.id if patient else None)
    db.commit()
    pdf = render_document(doctor, patient, body.titre, body.contenu)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="document.pdf"'})
