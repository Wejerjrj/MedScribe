"""Celery worker: audio processing (file or live listening) and scheduled tasks (reminders, drug registry, backup, sealing
of the log, incidents, purges). A task never raises: the failure is logged without data, and tried again at the next
round."""

import io
import logging
import os

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_process_init

from app import alertes, audit, cabinet_export, courriels, crypto, flux, llm, notes, push, retention, sauvegarde
from app.brouillon import remplir_brouillon
from app.config import get_settings
from app.database import SessionLocal
from app.i18n import langue_courante, t
from app.models import Consultation, Doctor

log = logging.getLogger("medscribe.worker")

# Initialisation de Celery avec Redis
celery_app = Celery("medscribe_worker", broker=get_settings().redis_url)

# Keeps the worker from running Whisper 15 times in parallel and blowing up the CPU
celery_app.conf.worker_concurrency = 1
# Local mode (AUDIO_TRAITEMENT_LOCAL): the task runs immediately in the API process, without Redis.
celery_app.conf.task_always_eager = get_settings().audio_traitement_local
# Text message reminders 24 h before appointments (step 11.12): every hour, at :05 (docker-compose "beat" service).
celery_app.conf.beat_schedule = {
    "rappels-24h": {"task": "envoyer_rappels", "schedule": crontab(minute=5)},
    # Step 13.8c: Israeli drug list updated every Sunday at 1 am UTC (4 am in Israel).
    "maj-registre-israel": {"task": "maj_registre_israel", "schedule": crontab(minute=0, hour=1, day_of_week=0)},
    # Step 14.3c: audio of cut listenings never resumed (7 days), transcribed then erased, every night.
    # Step 14.4a: access log sealed every hour; erased after its retention period, checked at every run.
    "sceller-journal": {"task": "sceller_journal", "schedule": crontab(minute=15)},
    # Step 14.4b: encrypted audio forgotten in AUDIO_TMP_DIR (worker stopped in the middle of an analysis), 24 h, every
    # night.
    "purger-audio-orphelin": {"task": "purger_audio_orphelin", "schedule": crontab(minute=45, hour=2)},
    # Step 14.4c: encrypted backup of the database then reading back of the copy (if BACKUP_DIR is set), every night.
    "sauvegarde-nocturne": {"task": "sauvegarde_nocturne", "schedule": crontab(minute=15, hour=3)},
    # Step 14.6: detection of security incidents (bulk access, burst of failed logins, altered log).
    "detecter-incidents": {"task": "detecter_incidents", "schedule": crontab(minute="*/15")},
    "purger-audio-abandonne": {"task": "purger_audio_abandonne", "schedule": crontab(minute=30, hour=2)},
    # Step 16.5c: e-mails never attached to a patient (90 days) and spam (30 days), erased every night.
    "purger-courriels": {"task": "purger_courriels", "schedule": crontab(minute=50, hour=2)},
    # Step 19.7: practice exports erased 24 h after being ready (checked every hour).
    "purger-exports": {"task": "purger_exports", "schedule": crontab(minute=55)},
}
celery_app.conf.timezone = "UTC"


@worker_process_init.connect
def precharger(**_) -> None:
    """Whisper models loaded as soon as the worker starts (step 13.1f1e4; downloaded beforehand by `app.modeles`).
    A failure never stops the worker from starting: the transcription will give its usual clear error."""
    if get_settings().audio_traitement_local:
        return  # the audio is processed by the API itself: no worker to prepare
    try:
        llm.precharger_whisper()
    except Exception:
        log.exception("Préchargement de Whisper impossible ; nouvel essai à la première transcription.")


@celery_app.task(name="purger_audio_abandonne")
def purger_audio_abandonne_celery() -> int:
    """Step 14.3c: see `flux.purger_abandonnes`. Never raises: a failure is tried again the next night."""
    try:
        with SessionLocal() as db:
            return flux.purger_abandonnes(db)
    except Exception:
        log.exception("Effacement de l'audio des écoutes abandonnées impossible ; nouvel essai la nuit prochaine.")
        return 0


@celery_app.task(name="export_cabinet")
def export_cabinet_celery(export_id: int) -> None:
    """Step 19.7: see `cabinet_export.fabriquer` (never raises)."""
    cabinet_export.fabriquer(export_id)


@celery_app.task(name="purger_exports")
def purger_exports_celery() -> int:
    """Step 19.7: see `cabinet_export.purger`. Never raises: a failure is tried again the next hour."""
    try:
        with SessionLocal() as db:
            return cabinet_export.purger(db)
    except Exception:
        log.exception("Effacement des exports du cabinet impossible ; nouvel essai dans une heure.")
        return 0


@celery_app.task(name="purger_courriels")
def purger_courriels_celery() -> int:
    """Step 16.5c: see `courriels.purger`. Never raises: a failure is tried again the next night."""
    try:
        with SessionLocal() as db:
            n = courriels.purger(db)
            db.commit()
            return n
    except Exception:
        log.exception("Effacement des e-mails non rattachés impossible ; nouvel essai la nuit prochaine.")
        return 0


@celery_app.task(name="purger_audio_orphelin")
def purger_audio_orphelin_celery() -> int:
    """Step 14.4b: see `retention.purger_audio_orphelin`. Never raises."""
    try:
        return retention.purger_audio_orphelin(get_settings().audio_tmp_dir)
    except Exception:
        log.exception("Effacement de l'audio oublié impossible ; nouvel essai la nuit prochaine.")
        return 0


@celery_app.task(name="sauvegarde_nocturne")
def sauvegarde_nocturne_celery() -> bool:
    """Step 14.4c: encrypted copy of the database in `BACKUP_DIR`, reopened and read back at once. False = nothing written
    (folder not set) or unreadable copy (error in the logs, to watch). Never raises."""
    dossier = get_settings().backup_dir
    if not dossier:
        return False
    try:
        copie = sauvegarde.sauvegarder(dossier)
        sauvegarde.controler(copie)
        return True
    except Exception:
        log.exception("Sauvegarde de la base impossible ou illisible ; nouvel essai la nuit prochaine.")
        return False


@celery_app.task(name="detecter_incidents")
def detecter_incidents_celery() -> int:
    """Step 14.6: see `alertes.detecter`. Returns the number of new alerts. Never raises."""
    try:
        with SessionLocal() as db:
            return len(alertes.detecter(db))
    except Exception:
        log.exception("Détection d'incidents impossible ; nouvel essai dans 15 minutes.")
        return 0


@celery_app.task(name="sceller_journal")
def sceller_journal_celery() -> bool:
    """Step 14.4a: seals the access log, erases what is past its retention period and checks the chain (an altered or
    missing line = an error in the logs, to watch). Never raises."""
    try:
        with SessionLocal() as db:
            audit.sceller(db)
            audit.purger(db)
            r = audit.verifier(db)
        if r["alterees"] or r["manquantes"]:
            log.error("Journal des accès altéré : lignes modifiées %s, lignes manquantes %s", r["alterees"], r["manquantes"])
            return False
        return True
    except Exception:
        log.exception("Scellé du journal des accès impossible ; nouvel essai dans une heure.")
        return False


@celery_app.task(name="maj_registre_israel")
def maj_registre_israel_celery() -> bool:
    """Step 13.8c: downloads the Israeli registry, checks it and writes the lists into the folder shared with the API
    (`MEDICAMENTS_MAJ_DIR`), which rereads them on its own. List refused or network down: lists unchanged."""
    from pathlib import Path

    from app.data import maj_israel

    dossier = get_settings().medicaments_maj_dir
    if not dossier:
        log.info("MEDICAMENTS_MAJ_DIR vide : pas de mise à jour automatique de la liste des médicaments.")
        return False
    return maj_israel.mettre_a_jour(Path(dossier))


@celery_app.task(name="envoyer_rappels")
def envoyer_rappels_celery() -> dict:
    from app import rappels

    with SessionLocal() as db:
        return rappels.envoyer_rappels(db)


@celery_app.task(name="envoyer_notification")
def envoyer_notification_celery(doctor_id: int, sujet: int) -> int:
    """Notification to the doctor's devices (18.7g): never anything medical, see app/push.py. `sujet`: its rank in
    `push.SUJETS` (Redis sees only numbers)."""
    with SessionLocal() as db:
        return push.envoyer(db, doctor_id, list(push.SUJETS)[sujet])


@celery_app.task(name="process_audio_task")
def process_audio_task_celery(cid: int, doctor_id: int, tmp_path: str):
    """Transcribes and analyses the audio in a process fully isolated from the API."""
    with SessionLocal() as db:
        # The doctor's language (step 11.9): report, warnings and error messages of this background task.
        doctor = db.get(Doctor, doctor_id)  # their writing preferences apply to the report
        langue = (doctor.langue if doctor else None) or "fr"
        jeton = langue_courante.set(langue)
        try:
            # Patient record (13.1f3c): to recognise a badly transcribed name, never a source of the day's facts. Read in a
            # separate session: the consultation is re-read AFTER the analysis (removed in the meantime? nothing to do).
            with SessionLocal() as lecture:
                avant = lecture.get(Consultation, cid)
                dossier = llm.dossier_medical(avant.patient) if avant is not None else ""
            # Encrypted audio on the disk (14.3f2): decrypted in memory only; changed or unreadable → error.
            audio = io.BytesIO(crypto.lire_chiffre(tmp_path))
            ex = llm.compte_rendu.extract_from_audio(audio, doctor.prompt_personnalise if doctor else None, langue, dossier)

            c = db.get(Consultation, cid)
            if c is None or c.status != "processing":
                return
            remplir_brouillon(c, ex, llm.dossier_medical(c.patient), langue)

            audit.log(db, doctor_id, "process_audio", "consultation", c.id)
            db.commit()
            push.prevenir(doctor_id, "brouillon")  # 18.7g: the doctor may be on another page, or elsewhere
        except Exception as e:
            log.error("Erreur de traitement audio : %s", type(e).__name__)
            db.rollback()
            c = db.get(Consultation, cid)
            if c is not None:
                _en_erreur(db, c, e)
        finally:
            langue_courante.reset(jeton)
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


def _en_erreur(db, c: Consultation, e: Exception) -> None:
    """The consultation goes to error; the doctor reads the AI's message, otherwise a general message (never the detail of
    an exception, which could contain data)."""
    c.status = "error"
    c.warnings = [str(e) if isinstance(e, llm.LLMError) else t("serveur.analyse_erreur_inattendue")]
    db.commit()


@celery_app.task(name="transcrire_flux")
def transcrire_flux_celery(cid: int, doctor_id: int, fin: bool = False, envoyes: list[int] | None = None):
    """Live listening (step 13.1b): transcribes the audio that arrived; once the recording is finished and everything
    transcribed, writes the draft exactly as for an audio file. A failure during the recording keeps the chunks for the
    next round; at the end, the consultation goes to error but the audio stays in the database (nothing is erased).
    `envoyes` = [segment, number of chunks] given by the browser at the end: compared UNDER the lock, when no round is
    transcribing (and erasing) a chunk at the same time."""
    with flux.verrou(cid, attendre=fin) as pris:
        if not pris:
            return  # a round is in progress: it will take this chunk, otherwise the next chunk or the end will
        with SessionLocal() as db:
            doctor = db.get(Doctor, doctor_id)
            langue = (doctor.langue if doctor else None) or "fr"
            jeton = langue_courante.set(langue)
            try:
                c = db.get(Consultation, cid)
                if c is None or c.status != "processing" or c.flux is None:
                    return
                if envoyes:
                    flux.signaler_manquants(db, c.flux, *envoyes)
                if not flux.avancer(db, c):
                    notes.mettre_a_jour(db, c, langue)  # live notes (13.1d); a failure touches nothing else
                    return
                if len(c.transcription or "") < 10:
                    raise llm.LLMError(t("serveur.aucune_parole"), status=422)
                ex = llm.compte_rendu.extract_from_text(c.transcription, doctor.prompt_personnalise if doctor else None,
                                                        langue, llm.dossier_medical(c.patient))
                alertes = [t(cle) for cle in c.flux.alertes or []]
                remplir_brouillon(c, ex, llm.dossier_medical(c.patient), langue)
                c.warnings = alertes + c.warnings
                db.delete(c.flux)
                audit.log(db, doctor_id, "process_audio", "consultation", c.id)
                db.commit()
                push.prevenir(doctor_id, "brouillon")
            except Exception as e:
                log.error("Erreur de l'écoute en direct : %s", type(e).__name__)
                db.rollback()
                c = db.get(Consultation, cid)
                if c is not None and c.flux is not None and c.flux.termine:
                    _en_erreur(db, c, e)
            finally:
                langue_courante.reset(jeton)
