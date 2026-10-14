import logging
import os
import tempfile
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app import audit, consentement, llm
from app.brouillon import expirer_si_bloquee, remplir_brouillon
from app.config import get_settings
from app.database import get_db
from app.models import Consultation, Doctor, Fichier, Patient
from app.pdf import render_pdf
from app.routers import agenda
from app.routers.agenda import fuseau_medecin
from app.routers.patients import get_patient_or_404
from app.schemas import (
    ComplementIn,
    ConsentementIn,
    ConsultationOut,
    ConsultationUpdate,
    Extraction,
    FichierOut,
    SuppressionOut,
    TextIn,
)
from app.security import current_doctor, generate_limiter
from app.worker import process_audio_task_celery

log = logging.getLogger("medscribe.consultations")
router = APIRouter(prefix="/api", tags=["consultations"])

ALLOWED_AUDIO = {".mp3", ".wav", ".m4a", ".webm", ".ogg", ".mp4", ".flac"}
COMPLEMENTS_MAX = 50  # par consultation : borne la taille de la colonne chiffrée et du PDF


def _get_consultation(db: Session, doctor: Doctor, cid: int, archive: bool = False) -> Consultation:
    """Même réponse qu'un id inexistant pour la consultation d'un autre médecin. Archivée (elle ou son patient) =
    invisible, sauf pour la restauration (`archive=True`)."""
    c = db.get(Consultation, cid)
    if c is None or c.patient.doctor_id != doctor.id or c.patient.archived_at is not None \
            or (c.archived_at is not None) != archive:
        raise HTTPException(404, "Consultation introuvable.")
    return c


def _require_editable(c: Consultation) -> None:
    """Seul un brouillon prêt peut être modifié ou validé."""
    if c.status == "validated":
        raise HTTPException(409, "Consultation validée : elle n'est plus modifiable.")
    if c.status == "processing":
        raise HTTPException(409, "L'IA est encore en train de traiter cette consultation.")
    if c.status == "error":
        raise HTTPException(409, "Le traitement IA a échoué : supprimez cette consultation et recommencez.")


def _tracer_creation(db: Session, doctor: Doctor, patient: Patient, c: Consultation, action: str, saisie: str,
                     moment: datetime, consentement_pdf: Fichier | None = None) -> None:
    """Création d'une consultation + preuve du consentement : ligne de journal (sans le nom saisi) et PDF de
    consentement rattaché (étape 11.4) : celui du démarrage de l'enregistrement, sinon créé maintenant (fichier
    audio importé, texte collé)."""
    audit.log(db, doctor.id, "consentement", "consultation", c.id)
    audit.log(db, doctor.id, action, "consultation", c.id)
    consentement.lier(consentement_pdf or consentement.recueillir(db, doctor, patient, saisie, moment), c)


def _store(db: Session, doctor: Doctor, patient: Patient, ex: Extraction, source: str, saisie: str,
           moment: datetime) -> Consultation:
    c = Consultation(patient_id=patient.id, source=source)
    remplir_brouillon(c, ex, llm.dossier_medical(patient))
    db.add(c)
    db.flush()
    _tracer_creation(db, doctor, patient, c, "create", saisie, moment)
    db.commit()
    return c


def _llm_call(fn, *args) -> Extraction:
    try:
        return fn(*args)
    except llm.LLMError as e:
        raise HTTPException(e.status, str(e)) from e


@router.post("/patients/{patient_id}/consultations/text", status_code=201, response_model=ConsultationOut,
             dependencies=[Depends(generate_limiter)])
def create_from_text(patient_id: int, body: TextIn, db: Session = Depends(get_db),
                     doctor: Doctor = Depends(current_doctor), fuseau: ZoneInfo = Depends(fuseau_medecin)):
    patient = get_patient_or_404(db, doctor, patient_id)
    consentement.exiger(patient, body.consentement)
    moment = agenda.maintenant(fuseau)  # heure du consentement : avant l'analyse de l'IA
    ex = _llm_call(llm.extract_from_text, body.transcription, doctor.prompt_personnalise)  # style du médecin
    return _store(db, doctor, patient, ex, "texte", body.consentement, moment)


@router.post("/patients/{patient_id}/consentements", status_code=201, response_model=FichierOut)
def recueillir_consentement(patient_id: int, body: ConsentementIn, db: Session = Depends(get_db),
                            doctor: Doctor = Depends(current_doctor), fuseau: ZoneInfo = Depends(fuseau_medecin)):
    """Clic « Démarrer l'enregistrement » (étape 11.4) : nom écrit par le patient vérifié, PDF de consentement rangé
    dans le dossier AVANT que le micro ne s'ouvre. Son id accompagne ensuite l'audio (`consentement_id`)."""
    f = consentement.recueillir(db, doctor, get_patient_or_404(db, doctor, patient_id), body.consentement,
                                agenda.maintenant(fuseau))
    db.commit()
    return f


@router.post("/patients/{patient_id}/consultations/audio", status_code=202, response_model=ConsultationOut,
             dependencies=[Depends(generate_limiter)])
def create_from_audio(patient_id: int, audio: UploadFile = File(...),
                      consentement_saisi: str = Form(..., max_length=210, alias="consentement"),
                      consentement_id: int | None = Form(None),
                      db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor),
                      fuseau: ZoneInfo = Depends(fuseau_medecin)):
    patient = get_patient_or_404(db, doctor, patient_id)
    consentement.exiger(patient, consentement_saisi)
    # Enregistrement fait dans l'application : son consentement a été recueilli au démarrage (vérifié AVANT d'écrire
    # l'audio). Fichier importé : le PDF est créé avec la consultation.
    pdf_consentement = consentement.rattacher(db, doctor, patient, consentement_id) if consentement_id else None
    moment = agenda.maintenant(fuseau)
    ext = os.path.splitext(audio.filename or "")[1].lower()
    if ext not in ALLOWED_AUDIO:
        raise HTTPException(415, f"Format non supporté. Formats acceptés : {', '.join(sorted(ALLOWED_AUDIO))}.")

    settings = get_settings()
    max_mb = settings.max_audio_mb
    limit = max_mb * 1024 * 1024
    # Le worker tourne dans un autre conteneur : l'audio doit être écrit dans un dossier qu'il voit aussi (AUDIO_TMP_DIR).
    if settings.audio_tmp_dir:
        os.makedirs(settings.audio_tmp_dir, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext, dir=settings.audio_tmp_dir or None)
    try:
        size = 0
        while chunk := audio.file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, f"Fichier trop volumineux (maximum {max_mb} Mo).")
            tmp.write(chunk)
        tmp.close()
        if size == 0:
            raise HTTPException(400, "Le fichier audio est vide.")

        # Brouillon « en cours » : le front l'interroge jusqu'à ce que l'IA ait terminé.
        c = Consultation(
            patient_id=patient.id, source="audio", status="processing", transcription="",
            compte_rendu={"motif_consultation": "", "symptomes": [], "diagnostic_presume": ""},
            ordonnance={"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
            warnings=[], model="processing", prompt_version="processing",
        )
        db.add(c)
        db.flush()
        _tracer_creation(db, doctor, patient, c, "create_async", consentement_saisi, moment, pdf_consentement)
        db.commit()
        db.refresh(c)
    except BaseException:
        # Quoi qu'il arrive avant le lancement de la tâche, on ne laisse pas d'audio sur le disque.
        tmp.close()
        if os.path.exists(tmp.name):
            os.remove(tmp.name)
        raise

    try:
        process_audio_task_celery.delay(c.id, doctor.id, tmp.name)
    except Exception:
        # File d'attente (Redis) indisponible : la tâche ne partira jamais. On ne laisse ni audio orphelin sur le
        # disque ni consultation bloquée « en cours » ; le médecin peut relancer.
        log.exception("Impossible de mettre l'analyse audio en file d'attente.")
        if os.path.exists(tmp.name):
            os.remove(tmp.name)
        c.status = "error"
        c.warnings = ["Le service d'analyse audio est indisponible : supprimez cette consultation et réessayez."]
        db.commit()
        raise HTTPException(503, "Le service d'analyse audio est momentanément indisponible. Réessayez.") from None
    return c


@router.get("/consultations/{cid}", response_model=ConsultationOut)
def read_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid)
    if expirer_si_bloquee(c):  # le worker a planté ou perdu la tâche : le médecin n'attend pas indéfiniment
        db.commit()
    if c.status != "processing":  # le front interroge toutes les 2,5 s : on n'inonde pas le journal d'audit
        audit.log(db, doctor.id, "view", "consultation", c.id)
        db.commit()
    return c


@router.patch("/consultations/{cid}", response_model=ConsultationOut)
def update_consultation(cid: int, body: ConsultationUpdate, db: Session = Depends(get_db),
                        doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid)
    _require_editable(c)
    c.compte_rendu = body.compte_rendu.model_dump(exclude_none=True)  # pas de champ « antécédents » vide
    c.ordonnance = body.ordonnance.model_dump()
    # La validation passe uniquement par POST /consultations/{id}/validate (verrouillage + mémoire patient).
    audit.log(db, doctor.id, "update", "consultation", c.id)
    db.commit()
    return c


@router.post("/consultations/{cid}/validate", response_model=ConsultationOut)
def validate_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid)
    if c.status == "validated":
        raise HTTPException(409, "Consultation déjà validée.")
    _require_editable(c)
    c.status, c.validated_at = "validated", datetime.now(UTC)
    audit.log(db, doctor.id, "validate", "consultation", c.id)
    db.commit()
    return c


def ajouter_complement(c: Consultation, texte: str) -> str | None:
    """Ajoute un complément daté (bouton du médecin ou Jarvis). Renvoie un message d'erreur, ou None si c'est fait.
    Le compte-rendu validé n'est jamais réécrit et un complément ne se modifie ni ne se supprime : une erreur se corrige
    par un nouveau complément (traçabilité du dossier médical)."""
    if c.status != "validated":
        return "Seule une consultation validée reçoit des compléments : un brouillon se modifie directement."
    if len(c.complements or []) >= COMPLEMENTS_MAX:
        return f"Nombre maximal de compléments atteint ({COMPLEMENTS_MAX})."
    # Nouvelle liste (et non append) : sinon SQLAlchemy ne voit pas la modification de la colonne JSON.
    c.complements = [*(c.complements or []), {"date": datetime.now(UTC).isoformat(), "texte": texte}]
    return None


@router.post("/consultations/{cid}/complements", status_code=201, response_model=ConsultationOut)
def add_complement(cid: int, body: ComplementIn, db: Session = Depends(get_db),
                   doctor: Doctor = Depends(current_doctor)):
    """Ajout daté à une consultation validée (voir ajouter_complement)."""
    c = _get_consultation(db, doctor, cid)
    erreur = ajouter_complement(c, body.texte)
    if erreur:
        raise HTTPException(409, erreur)
    audit.log(db, doctor.id, "complement", "consultation", c.id)
    db.commit()
    return c


@router.get("/consultations/{cid}/pdf")
def consultation_pdf(cid: int, kind: str = Query("cr", pattern="^(cr|ordonnance)$"),
                     db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid)
    if c.status != "validated":
        raise HTTPException(409, "Validez la consultation avant d'exporter un PDF.")
    audit.log(db, doctor.id, f"pdf_{kind}", "consultation", c.id)
    db.commit()
    pdf = render_pdf(kind, doctor, c.patient, c)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{kind}_{c.id}.pdf"'})


@router.delete("/consultations/{cid}", response_model=SuppressionOut)
def delete_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Une consultation VALIDÉE fait partie du dossier médical : elle est archivée (masquée, restaurable), jamais
    effacée. Un brouillon ou une analyse en erreur (texte de l'IA non validé) est supprimé définitivement."""
    c = _get_consultation(db, doctor, cid)
    if c.status == "validated":
        c.archived_at = datetime.now(UTC)
        audit.log(db, doctor.id, "archive", "consultation", cid)
        db.commit()
        return SuppressionOut(resultat="archive")
    db.delete(c)
    audit.log(db, doctor.id, "delete", "consultation", cid)
    db.commit()
    return SuppressionOut(resultat="supprime")


@router.post("/consultations/{cid}/restore", response_model=ConsultationOut)
def restore_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid, archive=True)
    c.archived_at = None
    audit.log(db, doctor.id, "restore", "consultation", cid)
    db.commit()
    return c