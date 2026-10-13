import logging
import os

from celery import Celery

from app import audit, llm
from app.database import SessionLocal
from app.models import Consultation

log = logging.getLogger("medscribe.worker")

# Initialisation de Celery avec Redis
redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery("medscribe_worker", broker=redis_url)

# Empêche le worker de lancer Whisper 15 fois en parallèle et de faire exploser le CPU
celery_app.conf.worker_concurrency = 1

@celery_app.task(name="process_audio_task")
def process_audio_task_celery(cid: int, doctor_id: int, tmp_path: str):
    """Transcrit et analyse l'audio dans un processus totalement isolé de l'API."""
    with SessionLocal() as db:
        try:
            from app.models import Doctor
            doctor = db.get(Doctor, doctor_id)
            ex = llm.extract_from_audio(tmp_path)
            
            c = db.get(Consultation, cid)
            if c is None or c.status != "processing":
                return
                
            c.transcription = ex.transcription
            c.compte_rendu = ex.compte_rendu.model_dump()
            c.ordonnance = ex.ordonnance.model_dump()
            
            # 1. Avertissements de base (hallucinations/ancrage)
            warnings = llm.check_grounding(ex)
            
            # 2. Audit proactif (Ange Gardien)
            # (Remplace "historique_medical" par le nom exact de ta colonne si c'est "antecedents")
            patient_antecedents = getattr(c.patient, "historique_medical", "")
            alerte = llm.audit_pharmacologique(c.ordonnance, patient_antecedents)
            
            if alerte:
                warnings.insert(0, alerte)  # L'alerte vitale s'affiche tout en haut
                
            c.warnings = warnings
            c.model = llm.model_name(ex)[:60]
            c.prompt_version = llm.PROMPT_VERSION
            c.status = "draft"
            
            audit.log(db, doctor_id, "process_audio", "consultation", c.id)
            db.commit()
        except Exception as e:
            log.error("Erreur de traitement audio : %s", type(e).__name__)
            db.rollback()
            c = db.get(Consultation, cid)
            if c is not None:
                c.status = "error"
                c.warnings = [str(e) if isinstance(e, llm.LLMError) else "Erreur inattendue pendant l'analyse."]
                db.commit()
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)