"""Consultations: creation (dictated text, manual, audio file, live listening in chunks), consent, reading, draft
correction, validation (lock), dated additions, correction with the old version kept, PDF, archiving and restoring."""

import logging
import os
import tempfile
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit, consentement, flux, llm
from app.brouillon import expirer_si_bloquee, remplir_brouillon
from app.config import get_settings
from app.crypto import FichierChiffre
from app.database import get_db
from app.i18n import ErreurApi, t
from app.models import Consultation, Doctor, Fichier, FluxAudio, Patient
from app.pdf import render_pdf
from app.routers import agenda
from app.routers.agenda import fuseau_medecin
from app.routers.medicaments import est_medicament_valide
from app.routers.patients import get_patient_or_404
from app.schemas import (
    ComplementIn,
    ConsentementIn,
    ConsultationOut,
    ConsultationUpdate,
    DirectFinIn,
    DirectIn,
    Extraction,
    FichierOut,
    Medicament,
    ModificationIn,
    PaquetOut,
    SuppressionOut,
    TextIn,
)
from app.security import current_doctor, generate_limiter
from app.worker import process_audio_task_celery, transcrire_flux_celery

log = logging.getLogger("medscribe.consultations")
router = APIRouter(prefix="/api", tags=["consultations"])

ALLOWED_AUDIO = {".mp3", ".wav", ".m4a", ".webm", ".ogg", ".mp4", ".flac"}
COMPLEMENTS_MAX = 50  # per consultation: bounds the size of the encrypted column and of the PDF
VERSIONS_MAX = 50  # corrections after validation, per consultation (step 12.5)


def _get_consultation(db: Session, doctor: Doctor, cid: int, archive: bool = False) -> Consultation:
    """Same answer as a non-existent id for another doctor's consultation. Archived (it or its patient) = invisible,
    except for restoring (`archive=True`)."""
    c = db.get(Consultation, cid)
    if c is None or c.patient.doctor_id != doctor.id or c.patient.archived_at is not None \
            or (c.archived_at is not None) != archive:
        raise ErreurApi(404, "serveur.consultation_introuvable")
    return c


def _require_editable(c: Consultation) -> None:
    """Only a ready draft can be changed or validated."""
    if c.status == "validated":
        raise ErreurApi(409, "serveur.consultation_validee")
    if c.status == "processing":
        raise ErreurApi(409, "serveur.ia_en_cours")
    if c.status == "error":
        raise ErreurApi(409, "serveur.ia_echec")


def _tracer_creation(db: Session, doctor: Doctor, patient: Patient, c: Consultation, action: str, saisie: str,
                     moment: datetime, consentement_pdf: Fichier | None = None) -> None:
    """Creation of a consultation + proof of consent: log line (without the typed name) and attached consent PDF (step
    11.4): the one from the start of the recording, otherwise created now (imported audio file, pasted text)."""
    audit.log(db, doctor.id, "consentement", "consultation", c.id)
    audit.log(db, doctor.id, action, "consultation", c.id)
    consentement.lier(consentement_pdf or consentement.recueillir(db, doctor, patient, saisie, moment), c)


def _store(db: Session, doctor: Doctor, patient: Patient, ex: Extraction, source: str, saisie: str,
           moment: datetime) -> Consultation:
    c = Consultation(patient_id=patient.id, source=source)
    remplir_brouillon(c, ex, llm.dossier_medical(patient), doctor.langue)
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
    # The doctor's style and language (step 11.9): report written in THEIR language, whatever the language spoken.
    # Patient record (13.1f3c): to recognise a badly transcribed name, never a source of the day's facts.
    ex = _llm_call(llm.compte_rendu.extract_from_text, body.transcription, doctor.prompt_personnalise, doctor.langue,
                   llm.dossier_medical(patient))
    return _store(db, doctor, patient, ex, "texte", body.consentement, moment)


@router.post("/patients/{patient_id}/consultations/manuelle", status_code=201, response_model=ConsultationOut)
def create_manuelle(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """"Manual" (step 12.4): without recording. Nothing is recorded or sent to the AI: an empty draft, with the same
    fields as a recorded consultation, that the doctor writes themselves. Step 17.4 (owner's decision): no more reason
    asked for and no PDF filed in the record; an old screen that still sends "raison" is accepted (body ignored)."""
    c = _brouillon_manuel(db, get_patient_or_404(db, doctor, patient_id))
    audit.log(db, doctor.id, "create_manuelle", "consultation", c.id)
    db.commit()
    return c


def _brouillon_manuel(db: Session, patient: Patient, motif: str = "", medicaments: list[dict] | None = None,
                      alertes: list[str] | None = None) -> Consultation:
    """Draft "without recording" with all the fields of a recorded consultation (12.4, 17.4, 19.1)."""
    c = Consultation(patient_id=patient.id, source="manuel", status="draft", transcription="",
                     compte_rendu={"motif_consultation": motif, "symptomes": [], "examen_clinique": [],
                                   "diagnostic_presume": "", "mesures": {"poids_kg": None, "taille_cm": None}},
                     ordonnance={"medicaments": medicaments or [], "examens_a_realiser": [],
                                 "recommandations_generales": ""},
                     warnings=alertes or [], model="", prompt_version="")
    db.add(c)
    db.flush()
    return c


@router.post("/consultations/{cid}/renouveler", status_code=201, response_model=ConsultationOut)
def renouveler(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """"Renew the prescription" (step 19.1): from a validated consultation, a draft without recording with the same drugs
    and dosages, and the reason "Prescription renewal" in the doctor's language, to reread and validate. Nothing is
    sent to the AI and the original does not change; a drug that has left the registry since is kept and flagged: it is
    up to the doctor to decide."""
    c = renouvellement(db, doctor, _get_consultation(db, doctor, cid))
    db.commit()
    return c


def renouvellement(db: Session, doctor: Doctor, origine: Consultation) -> Consultation:
    """The renewal rule (button 19.1 and Jarvis 19.1b); `origine` is already checked as belonging to the doctor. ErreurApi
    if it is not validated or has no drug; the commit is left to the caller."""
    if origine.status != "validated":
        raise ErreurApi(409, "serveur.renouvellement_brouillon")
    medicaments = [Medicament.model_validate(m).model_dump() for m in (origine.ordonnance or {}).get("medicaments") or []]
    if not medicaments:
        raise ErreurApi(422, "serveur.renouvellement_sans_medicament")
    alertes = [t("serveur.renouvellement_hors_registre", doctor.langue, nom=m["nom"])
               for m in medicaments if not est_medicament_valide(m["nom"])]
    c = _brouillon_manuel(db, origine.patient, t("serveur.renouvellement_motif", doctor.langue), medicaments, alertes)
    audit.log(db, doctor.id, "renouveler_ordonnance", "consultation", c.id)
    return c


@router.post("/patients/{patient_id}/consentements", status_code=201, response_model=FichierOut)
def recueillir_consentement(patient_id: int, body: ConsentementIn, db: Session = Depends(get_db),
                            doctor: Doctor = Depends(current_doctor), fuseau: ZoneInfo = Depends(fuseau_medecin)):
    """Click on "Start recording" (step 11.4): name written by the patient checked, consent PDF filed in the record BEFORE
    the microphone opens. Its id then goes with the audio (`consentement_id`)."""
    f = consentement.recueillir(db, doctor, get_patient_or_404(db, doctor, patient_id), body.consentement,
                                agenda.maintenant(fuseau))
    db.commit()
    return f


def _en_cours(patient: Patient) -> Consultation:
    """Draft "in progress": the front end polls it until the AI has finished."""
    return Consultation(
        patient_id=patient.id, source="audio", status="processing", transcription="",
        compte_rendu={"motif_consultation": "", "symptomes": [], "diagnostic_presume": ""},
        ordonnance={"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
        warnings=[], model="processing", prompt_version="processing",
    )


@router.post("/patients/{patient_id}/consultations/audio", status_code=202, response_model=ConsultationOut,
             dependencies=[Depends(generate_limiter)])
def create_from_audio(patient_id: int, audio: UploadFile = File(...),
                      consentement_saisi: str = Form(..., max_length=210, alias="consentement"),
                      consentement_id: int | None = Form(None),
                      db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor),
                      fuseau: ZoneInfo = Depends(fuseau_medecin)):
    patient = get_patient_or_404(db, doctor, patient_id)
    consentement.exiger(patient, consentement_saisi)
    # Recording made in the application: its consent was collected at the start (checked BEFORE writing the audio). Imported
    # file: the PDF is created with the consultation.
    pdf_consentement = consentement.rattacher(db, doctor, patient, consentement_id) if consentement_id else None
    moment = agenda.maintenant(fuseau)
    ext = os.path.splitext(audio.filename or "")[1].lower()
    if ext not in ALLOWED_AUDIO:
        raise ErreurApi(415, "serveur.format_audio", formats=", ".join(sorted(ALLOWED_AUDIO)))

    settings = get_settings()
    max_mb = settings.max_audio_mb
    limit = max_mb * 1024 * 1024
    # The worker runs in another container: the audio must be written to a folder it also sees (AUDIO_TMP_DIR).
    # It waits there encrypted (step 14.3f2): the worker decrypts it only in memory, for Whisper.
    if settings.audio_tmp_dir:
        os.makedirs(settings.audio_tmp_dir, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".audio", dir=settings.audio_tmp_dir or None)  # noqa: SIM115 (gardé pour le worker)
    try:
        chiffre = FichierChiffre(tmp)
        size = 0
        while chunk := audio.file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise ErreurApi(413, "serveur.audio_trop_gros", max=max_mb)
            chiffre.write(chunk)
        chiffre.close()
        if size == 0:
            raise ErreurApi(400, "serveur.audio_vide")

        c = _en_cours(patient)
        db.add(c)
        db.flush()
        _tracer_creation(db, doctor, patient, c, "create_async", consentement_saisi, moment, pdf_consentement)
        db.commit()
        db.refresh(c)
    except BaseException:
        # Whatever happens before the task is launched, no audio is left on the disk.
        tmp.close()
        if os.path.exists(tmp.name):
            os.remove(tmp.name)
        raise

    try:
        process_audio_task_celery.delay(c.id, doctor.id, tmp.name)
    except Exception:
        # Queue (Redis) unavailable: the task will never go out. Neither orphan audio on the disk nor a consultation stuck
        # "in progress" is left; the doctor can retry.
        log.exception("Impossible de mettre l'analyse audio en file d'attente.")
        if os.path.exists(tmp.name):
            os.remove(tmp.name)
        c.status = "error"
        c.warnings = [t("serveur.audio_service_indisponible")]
        db.commit()
        raise ErreurApi(503, "serveur.audio_indisponible") from None
    return c


# ---------- Live listening (step 13.1b, app/flux.py) ----------

@router.post("/patients/{patient_id}/consultations/direct", status_code=201, response_model=ConsultationOut,
             dependencies=[Depends(generate_limiter)])
def demarrer_direct(patient_id: int, body: DirectIn, db: Session = Depends(get_db),
                    doctor: Doctor = Depends(current_doctor), fuseau: ZoneInfo = Depends(fuseau_medecin)):
    """Click on "Start": the consultation is created at the start of the recording, "in progress" until the draft; the
    audio then arrives in chunks, transcribed as it goes."""
    patient = get_patient_or_404(db, doctor, patient_id)
    consentement.exiger(patient, body.consentement)
    pdf_consentement = (consentement.rattacher(db, doctor, patient, body.consentement_id)
                        if body.consentement_id else None)
    c = _en_cours(patient)
    c.flux = FluxAudio()
    db.add(c)
    db.flush()
    _tracer_creation(db, doctor, patient, c, "create_direct", body.consentement, agenda.maintenant(fuseau),
                     pdf_consentement)
    db.commit()
    db.refresh(c)
    return c


def _flux_ouvert(c: Consultation) -> FluxAudio:
    """Recording not finished. Expired after a long cut (13.1c), it reopens: nothing was erased, and a chunk that arrives
    after the PC wakes up is never lost."""
    if c.status not in ("processing", "error") or c.flux is None or c.flux.termine:
        raise ErreurApi(409, "serveur.direct_termine")
    c.status, c.warnings = "processing", []
    return c.flux


@router.post("/consultations/{cid}/direct/paquets", status_code=202, response_model=PaquetOut)
def recevoir_paquet(cid: int, paquet: UploadFile = File(...),
                    segment: int = Form(..., ge=0, lt=flux.SEGMENT_MAX), numero: int = Form(..., ge=0, lt=flux.PAQUET_MAX),
                    duree_ms: int = Form(0, ge=0, le=flux.DUREE_PAQUET_MAX_MS),
                    db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Chunk of ~30 s sent during the recording: stored (encrypted), then transcribed as soon as possible. Sent twice
    (network), it is kept only once. `duree_ms`: its duration, counted for the 1 h limit (13.1c)."""
    c = _get_consultation(db, doctor, cid)
    f = _flux_ouvert(c)
    max_mb = get_settings().flux_paquet_max_mb
    contenu = paquet.file.read(max_mb * 1024 * 1024 + 1)
    if len(contenu) > max_mb * 1024 * 1024:
        raise ErreurApi(413, "serveur.audio_trop_gros", max=max_mb)
    if not contenu:
        raise ErreurApi(400, "serveur.audio_vide")
    try:
        recu = flux.recevoir(db, f, segment, numero, contenu, duree_ms)
        db.commit()
    except IntegrityError:  # the same chunk received twice at the same moment
        db.rollback()
        return {"recu": False}
    if recu:
        try:
            transcrire_flux_celery.delay(c.id, doctor.id)
        except Exception:  # queue unavailable: the chunk is kept, the next one (or the end) will pick it up
            log.exception("Impossible de mettre la transcription en direct en file d'attente.")
    db.expire_all()  # live notes (13.1d) written by the task (local mode: in another session, just now)
    return {"recu": recu, "notes": (c.flux.notes if c.flux else None) or []}


@router.post("/consultations/{cid}/direct/reprise", response_model=ConsultationOut)
def reprendre_direct(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """"Resume" after a cut (step 13.1c): the SAME consultation continues with a new recorder, number `direct.segment`.
    The browser first sends the chunks it kept from the old one (otherwise the server, seeing the new one, closes the
    old one and reports a missing passage)."""
    c = _get_consultation(db, doctor, cid)
    f = _flux_ouvert(c)
    if f.prochain_segment >= flux.SEGMENT_MAX:
        raise ErreurApi(409, "serveur.direct_trop_de_reprises")
    f.mis_a_jour = datetime.now(UTC)  # the expiry delay starts again
    audit.log(db, doctor.id, "reprise_direct", "consultation", c.id)
    db.commit()
    db.refresh(c)
    return c


@router.post("/consultations/{cid}/direct/fin", status_code=202, response_model=ConsultationOut)
def terminer_direct(cid: int, body: DirectFinIn | None = None, db: Session = Depends(get_db),
                    doctor: Doctor = Depends(current_doctor)):
    """"Finish": the rest is transcribed, then the draft written. Can be sent again if the queue was unavailable (nothing
    is lost in the meantime). On a consultation in error that kept its audio (writing failed, worker stopped, cut never
    resumed), this is "Retry" (step 13.1c)."""
    c = _get_consultation(db, doctor, cid)
    if c.status not in ("processing", "error") or c.flux is None:
        raise ErreurApi(409, "serveur.direct_termine")
    relance = c.status == "error"
    c.status, c.warnings = "processing", []
    c.flux.termine = True
    c.flux.mis_a_jour = datetime.now(UTC)
    audit.log(db, doctor.id, "relance_direct" if relance else "fin_direct", "consultation", c.id)
    db.commit()
    try:
        transcrire_flux_celery.delay(c.id, doctor.id, True, [body.segment, body.paquets] if body else None)
    except Exception:
        log.exception("Impossible de mettre la fin de l'écoute en direct en file d'attente.")
        raise ErreurApi(503, "serveur.audio_indisponible") from None
    db.refresh(c)
    return c


@router.get("/consultations/{cid}", response_model=ConsultationOut)
def read_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid)
    if expirer_si_bloquee(c):  # the worker crashed or lost the task: the doctor does not wait forever
        db.commit()
    if c.status != "processing":  # the front end polls every 2.5 s: we do not flood the audit log
        audit.log(db, doctor.id, "view", "consultation", c.id)
        db.commit()
    return c


@router.patch("/consultations/{cid}", response_model=ConsultationOut)
def update_consultation(cid: int, body: ConsultationUpdate, db: Session = Depends(get_db),
                        doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid)
    _require_editable(c)
    if body.transcription is not None:
        if c.source != "manuel":  # what was said and transcribed is not rewritten here
            raise ErreurApi(422, "serveur.transcription_non_modifiable")
        c.transcription = body.transcription  # the doctor's notes (consultation without recording, step 12.4)
    c.compte_rendu = body.compte_rendu.a_enregistrer()  # no empty "history" field
    c.ordonnance = body.ordonnance.model_dump()
    # Validation goes only through POST /consultations/{id}/validate (lock + patient memory).
    audit.log(db, doctor.id, "update", "consultation", c.id)
    db.commit()
    return c


@router.post("/consultations/{cid}/modification", response_model=ConsultationOut)
def modify_consultation(cid: int, body: ModificationIn, db: Session = Depends(get_db),
                        doctor: Doctor = Depends(current_doctor)):
    """Corrects a VALIDATED consultation (step 12.5, "in case the AI misheard"): report, prescription and transcript. The
    current version is never lost: it goes into `versions` with the date and the reason. A draft is changed directly
    (PATCH), without history."""
    c = _get_consultation(db, doctor, cid)
    if c.status != "validated":
        raise ErreurApi(409, "serveur.modification_brouillon")
    if not body.compte_rendu.motif_consultation.strip():
        raise ErreurApi(422, "serveur.motif_requis")
    compte_rendu = body.compte_rendu.a_enregistrer()
    ordonnance = body.ordonnance.model_dump()
    transcription = c.transcription if body.transcription is None else body.transcription
    if (compte_rendu, ordonnance, transcription) == (c.compte_rendu, c.ordonnance, c.transcription):
        return c  # nothing changed: no extra version
    if len(c.versions or []) >= VERSIONS_MAX:
        raise ErreurApi(409, "serveur.versions_max", max=VERSIONS_MAX)
    maintenant = datetime.now(UTC)
    # A new list (not append): otherwise SQLAlchemy does not see the change of the JSON column.
    ancienne = {"remplacee_le": maintenant.isoformat(), "raison": (body.raison or "").strip() or None,
                "compte_rendu": c.compte_rendu, "ordonnance": c.ordonnance, "transcription": c.transcription}
    c.versions = [*(c.versions or []), ancienne]
    c.compte_rendu, c.ordonnance, c.transcription, c.modifiee_le = compte_rendu, ordonnance, transcription, maintenant
    audit.log(db, doctor.id, "modification", "consultation", c.id)
    db.commit()
    return c


@router.post("/consultations/{cid}/validate", response_model=ConsultationOut)
def validate_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid)
    if c.status == "validated":
        raise ErreurApi(409, "serveur.deja_validee")
    _require_editable(c)
    if not (c.compte_rendu or {}).get("motif_consultation", "").strip():  # manual consultation left empty
        raise ErreurApi(422, "serveur.motif_requis")
    c.status, c.validated_at = "validated", datetime.now(UTC)
    audit.log(db, doctor.id, "validate", "consultation", c.id)
    changements = _mesures_au_dossier(db, doctor, c)
    db.commit()
    c.dossier_mis_a_jour = changements  # not a column: only in this answer (the doctor's message)
    return c


def _mesures_au_dossier(db: Session, doctor: Doctor, c: Consultation) -> list[dict]:
    """Weight and height measured during the consultation → permanent record, at validation (13.1f2b, owner's choice: "the
    AI puts the weight and height in on its own", the doctor could correct them in the draft). Never at a correction
    after validation (12.5): it would put back the weight of an old consultation."""
    mesures, p = (c.compte_rendu or {}).get("mesures") or {}, c.patient
    changements = []
    for champ in ("poids_kg", "taille_cm"):
        valeur = mesures.get(champ)
        if isinstance(valeur, int | float) and valeur != getattr(p, champ):
            changements.append({"champ": champ, "avant": getattr(p, champ), "apres": valeur})
            setattr(p, champ, valeur)
    if changements:
        audit.log(db, doctor.id, "dossier_mesures", "patient", p.id)
    return changements


def ajouter_complement(c: Consultation, texte: str) -> str | None:
    """Adds a dated addition (doctor's button or Jarvis). Returns an error message, or None if it is done. The validated
    report is never rewritten and an addition is neither changed nor removed: a mistake is corrected by a new addition
    (traceability of the medical record)."""
    if c.status != "validated":
        return t("serveur.complement_brouillon")
    if len(c.complements or []) >= COMPLEMENTS_MAX:
        return t("serveur.complements_max", max=COMPLEMENTS_MAX)
    # A new list (not append): otherwise SQLAlchemy does not see the change of the JSON column.
    c.complements = [*(c.complements or []), {"date": datetime.now(UTC).isoformat(), "texte": texte}]
    return None


@router.post("/consultations/{cid}/complements", status_code=201, response_model=ConsultationOut)
def add_complement(cid: int, body: ComplementIn, db: Session = Depends(get_db),
                   doctor: Doctor = Depends(current_doctor)):
    """Dated addition to a validated consultation (see ajouter_complement)."""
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
    return reponse_pdf(db, doctor, _get_consultation(db, doctor, cid), kind)


def reponse_pdf(db: Session, doctor: Doctor, c: Consultation, kind: str) -> Response:
    """PDF of the report or the prescription, only for a validated consultation; logged. Shared with the "Archives" space
    (step 12.13)."""
    if c.status != "validated":
        raise ErreurApi(409, "serveur.pdf_non_valide")
    audit.log(db, doctor.id, f"pdf_{kind}", "consultation", c.id)
    db.commit()
    pdf = render_pdf(kind, doctor, c.patient, c)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{kind}_{c.id}.pdf"'})


@router.delete("/consultations/{cid}", response_model=SuppressionOut)
def delete_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """A VALIDATED consultation is part of the medical record: it is archived (hidden, restorable), never erased. A draft
    or an analysis in error (AI text not validated) is removed for good."""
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