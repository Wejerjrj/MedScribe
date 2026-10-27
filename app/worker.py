"""Worker Celery : traitement du son (fichier ou écoute en direct) et tâches planifiées (rappels, registre
des médicaments, sauvegarde, scellement du journal, incidents, purges). Une tâche ne lève jamais : l'échec est journalisé
sans donnée, et retenté au tour suivant."""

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

# Empêche le worker de lancer Whisper 15 fois en parallèle et de faire exploser le CPU
celery_app.conf.worker_concurrency = 1
# Mode local (AUDIO_TRAITEMENT_LOCAL) : la tâche s'exécute immédiatement dans le processus de l'API, sans Redis.
celery_app.conf.task_always_eager = get_settings().audio_traitement_local
# Rappels SMS 24 h avant les rendez-vous (étape 11.12) : toutes les heures, à h 05 (service « beat » de docker-compose).
celery_app.conf.beat_schedule = {
    "rappels-24h": {"task": "envoyer_rappels", "schedule": crontab(minute=5)},
    # Étape 13.8c : liste israélienne des médicaments remise à jour chaque dimanche à 1 h UTC (4 h en Israël).
    "maj-registre-israel": {"task": "maj_registre_israel", "schedule": crontab(minute=0, hour=1, day_of_week=0)},
    # Étape 14.3c : audio des écoutes coupées jamais reprises (7 jours), transcrit puis effacé, chaque nuit.
    # Étape 14.4a : journal des accès scellé chaque heure ; effacé après sa durée de conservation, vérifié à chaque passage.
    "sceller-journal": {"task": "sceller_journal", "schedule": crontab(minute=15)},
    # Étape 14.4b : audio chiffré oublié dans AUDIO_TMP_DIR (worker arrêté en pleine analyse), 24 h, chaque nuit.
    "purger-audio-orphelin": {"task": "purger_audio_orphelin", "schedule": crontab(minute=45, hour=2)},
    # Étape 14.4c : sauvegarde chiffrée de la base puis relecture de la copie (si BACKUP_DIR est renseigné), chaque nuit.
    "sauvegarde-nocturne": {"task": "sauvegarde_nocturne", "schedule": crontab(minute=15, hour=3)},
    # Étape 14.6 : détection d'incidents de sécurité (accès en masse, rafale de connexions échouées, journal altéré).
    "detecter-incidents": {"task": "detecter_incidents", "schedule": crontab(minute="*/15")},
    "purger-audio-abandonne": {"task": "purger_audio_abandonne", "schedule": crontab(minute=30, hour=2)},
    # Étape 16.5c : e-mails jamais rattachés à un patient (90 jours) et pourriels (30 jours), effacés chaque nuit.
    "purger-courriels": {"task": "purger_courriels", "schedule": crontab(minute=50, hour=2)},
    # Étape 19.7 : exports du cabinet effacés 24 h après être prêts (vérifié chaque heure).
    "purger-exports": {"task": "purger_exports", "schedule": crontab(minute=55)},
}
celery_app.conf.timezone = "UTC"


@worker_process_init.connect
def precharger(**_) -> None:
    """Modèles de Whisper chargés dès le démarrage du worker (étape 13.1f1e4 ; téléchargés avant par `app.modeles`).
    Un échec n'empêche jamais le worker de démarrer : la transcription donnera son erreur claire habituelle."""
    if get_settings().audio_traitement_local:
        return  # l'audio est traité par l'API elle-même : pas de worker à préparer
    try:
        llm.precharger_whisper()
    except Exception:
        log.exception("Préchargement de Whisper impossible ; nouvel essai à la première transcription.")


@celery_app.task(name="purger_audio_abandonne")
def purger_audio_abandonne_celery() -> int:
    """Étape 14.3c : voir `flux.purger_abandonnes`. Ne lève jamais : un échec se retente la nuit suivante."""
    try:
        with SessionLocal() as db:
            return flux.purger_abandonnes(db)
    except Exception:
        log.exception("Effacement de l'audio des écoutes abandonnées impossible ; nouvel essai la nuit prochaine.")
        return 0


@celery_app.task(name="export_cabinet")
def export_cabinet_celery(export_id: int) -> None:
    """Étape 19.7 : voir `cabinet_export.fabriquer` (ne lève jamais)."""
    cabinet_export.fabriquer(export_id)


@celery_app.task(name="purger_exports")
def purger_exports_celery() -> int:
    """Étape 19.7 : voir `cabinet_export.purger`. Ne lève jamais : un échec se retente l'heure suivante."""
    try:
        with SessionLocal() as db:
            return cabinet_export.purger(db)
    except Exception:
        log.exception("Effacement des exports du cabinet impossible ; nouvel essai dans une heure.")
        return 0


@celery_app.task(name="purger_courriels")
def purger_courriels_celery() -> int:
    """Étape 16.5c : voir `courriels.purger`. Ne lève jamais : un échec se retente la nuit suivante."""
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
    """Étape 14.4b : voir `retention.purger_audio_orphelin`. Ne lève jamais."""
    try:
        return retention.purger_audio_orphelin(get_settings().audio_tmp_dir)
    except Exception:
        log.exception("Effacement de l'audio oublié impossible ; nouvel essai la nuit prochaine.")
        return 0


@celery_app.task(name="sauvegarde_nocturne")
def sauvegarde_nocturne_celery() -> bool:
    """Étape 14.4c : copie chiffrée de la base dans `BACKUP_DIR`, aussitôt rouverte et relue. False = rien d'écrit
    (dossier non réglé) ou copie illisible (erreur dans les journaux, à surveiller). Ne lève jamais."""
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
    """Étape 14.6 : voir `alertes.detecter`. Renvoie le nombre de nouvelles alertes. Ne lève jamais."""
    try:
        with SessionLocal() as db:
            return len(alertes.detecter(db))
    except Exception:
        log.exception("Détection d'incidents impossible ; nouvel essai dans 15 minutes.")
        return 0


@celery_app.task(name="sceller_journal")
def sceller_journal_celery() -> bool:
    """Étape 14.4a : scelle le journal des accès, efface ce qui a dépassé sa durée de conservation et vérifie la chaîne
    (une ligne altérée ou manquante = erreur dans les journaux, à surveiller). Ne lève jamais."""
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
    """Étape 13.8c : télécharge le registre israélien, le contrôle et écrit les listes dans le dossier partagé avec
    l'API (`MEDICAMENTS_MAJ_DIR`), qui les relit d'elle-même. Liste refusée ou réseau en panne : listes inchangées."""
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
    """Notification aux appareils du médecin (18.7g) : jamais rien de médical, voir app/push.py. `sujet` : son rang
    dans `push.SUJETS` (Redis ne voit que des numéros)."""
    with SessionLocal() as db:
        return push.envoyer(db, doctor_id, list(push.SUJETS)[sujet])


@celery_app.task(name="process_audio_task")
def process_audio_task_celery(cid: int, doctor_id: int, tmp_path: str):
    """Transcrit et analyse l'audio dans un processus totalement isolé de l'API."""
    with SessionLocal() as db:
        # Langue du médecin (étape 11.9) : compte-rendu, alertes et messages d'erreur de cette tâche de fond.
        doctor = db.get(Doctor, doctor_id)  # ses préférences de rédaction s'appliquent au compte-rendu
        langue = (doctor.langue if doctor else None) or "fr"
        jeton = langue_courante.set(langue)
        try:
            # Dossier du patient (13.1f3c) : reconnaître un nom mal transcrit, jamais une source de faits du jour. Lu
            # dans une session à part : la consultation est relue APRÈS l'analyse (supprimée pendant ? rien à faire).
            with SessionLocal() as lecture:
                avant = lecture.get(Consultation, cid)
                dossier = llm.dossier_medical(avant.patient) if avant is not None else ""
            # Audio chiffré sur le disque (14.3f2) : déchiffré en mémoire seulement ; modifié ou illisible → erreur.
            audio = io.BytesIO(crypto.lire_chiffre(tmp_path))
            ex = llm.compte_rendu.extract_from_audio(audio, doctor.prompt_personnalise if doctor else None, langue, dossier)

            c = db.get(Consultation, cid)
            if c is None or c.status != "processing":
                return
            remplir_brouillon(c, ex, llm.dossier_medical(c.patient), langue)

            audit.log(db, doctor_id, "process_audio", "consultation", c.id)
            db.commit()
            push.prevenir(doctor_id, "brouillon")  # 18.7g : le médecin peut être sur une autre page, ou ailleurs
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
    """La consultation passe en erreur ; le médecin lit le message de l'IA, sinon un message général (jamais le détail
    d'une exception, qui pourrait contenir une donnée)."""
    c.status = "error"
    c.warnings = [str(e) if isinstance(e, llm.LLMError) else t("serveur.analyse_erreur_inattendue")]
    db.commit()


@celery_app.task(name="transcrire_flux")
def transcrire_flux_celery(cid: int, doctor_id: int, fin: bool = False, envoyes: list[int] | None = None):
    """Écoute en direct (étape 13.1b) : transcrit l'audio arrivé ; une fois l'enregistrement terminé et tout transcrit,
    rédige le brouillon exactement comme pour un fichier audio. Un échec pendant l'enregistrement garde les paquets
    pour le tour suivant ; à la fin, la consultation passe en erreur mais l'audio reste en base (rien n'est effacé).
    `envoyes` = [segment, nombre de paquets] dit par le navigateur à la fin : comparé SOUS le verrou, quand aucun tour
    ne transcrit (et n'efface) de paquet en même temps."""
    with flux.verrou(cid, attendre=fin) as pris:
        if not pris:
            return  # un tour est en cours : il prendra ce paquet, sinon le paquet suivant ou la fin le feront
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
                    notes.mettre_a_jour(db, c, langue)  # notes en direct (13.1d) ; un échec ne touche à rien d'autre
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
