"""Consultations : création (texte dicté, manuelle, fichier audio, écoute en direct par
paquets), consentement, lecture, correction du brouillon, validation (verrouillage), compléments datés, correction avec
l'ancienne version gardée, PDF, archivage et restauration."""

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
COMPLEMENTS_MAX = 50  # par consultation : borne la taille de la colonne chiffrée et du PDF
VERSIONS_MAX = 50  # corrections après validation, par consultation (étape 12.5)


def _get_consultation(db: Session, doctor: Doctor, cid: int, archive: bool = False) -> Consultation:
    """Même réponse qu'un id inexistant pour la consultation d'un autre médecin. Archivée (elle ou son patient) =
    invisible, sauf pour la restauration (`archive=True`)."""
    c = db.get(Consultation, cid)
    if c is None or c.patient.doctor_id != doctor.id or c.patient.archived_at is not None \
            or (c.archived_at is not None) != archive:
        raise ErreurApi(404, "serveur.consultation_introuvable")
    return c


def _require_editable(c: Consultation) -> None:
    """Seul un brouillon prêt peut être modifié ou validé."""
    if c.status == "validated":
        raise ErreurApi(409, "serveur.consultation_validee")
    if c.status == "processing":
        raise ErreurApi(409, "serveur.ia_en_cours")
    if c.status == "error":
        raise ErreurApi(409, "serveur.ia_echec")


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
    # Style et langue du médecin (étape 11.9) : compte-rendu rédigé dans SA langue, quelle que soit celle parlée.
    # Dossier du patient (13.1f3c) : pour reconnaître un nom mal transcrit, jamais une source de faits du jour.
    ex = _llm_call(llm.compte_rendu.extract_from_text, body.transcription, doctor.prompt_personnalise, doctor.langue,
                   llm.dossier_medical(patient))
    return _store(db, doctor, patient, ex, "texte", body.consentement, moment)


@router.post("/patients/{patient_id}/consultations/manuelle", status_code=201, response_model=ConsultationOut)
def create_manuelle(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """« Manuel » (étape 12.4) : sans enregistrement. Rien n'est enregistré ni envoyé à l'IA : brouillon vide, avec
    les mêmes cases qu'une consultation enregistrée, que le médecin rédige lui-même. Étape 17.4 (décision du
    propriétaire) : plus de raison demandée ni de PDF rangé au dossier ; un ancien écran qui envoie encore
    « raison » est accepté (corps ignoré)."""
    c = _brouillon_manuel(db, get_patient_or_404(db, doctor, patient_id))
    audit.log(db, doctor.id, "create_manuelle", "consultation", c.id)
    db.commit()
    return c


def _brouillon_manuel(db: Session, patient: Patient, motif: str = "", medicaments: list[dict] | None = None,
                      alertes: list[str] | None = None) -> Consultation:
    """Brouillon « sans enregistrement » avec toutes les cases d'une consultation enregistrée (12.4, 17.4, 19.1)."""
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
    """« Renouveler l'ordonnance » (étape 19.1) : depuis une consultation validée, un brouillon sans enregistrement avec
    les mêmes médicaments et posologies, et le motif « Renouvellement d'ordonnance » dans la langue du médecin, à relire
    et valider. Rien n'est envoyé à l'IA et l'origine ne change pas ; un médicament sorti du registre depuis est gardé
    et signalé : c'est au médecin de décider."""
    c = renouvellement(db, doctor, _get_consultation(db, doctor, cid))
    db.commit()
    return c


def renouvellement(db: Session, doctor: Doctor, origine: Consultation) -> Consultation:
    """La règle du renouvellement (bouton 19.1 et Jarvis 19.1b) ; `origine` est déjà vérifiée comme étant au médecin.
    ErreurApi si elle n'est pas validée ou n'a aucun médicament ; le commit revient à l'appelant."""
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
    """Clic « Démarrer l'enregistrement » (étape 11.4) : nom écrit par le patient vérifié, PDF de consentement rangé
    dans le dossier AVANT que le micro ne s'ouvre. Son id accompagne ensuite l'audio (`consentement_id`)."""
    f = consentement.recueillir(db, doctor, get_patient_or_404(db, doctor, patient_id), body.consentement,
                                agenda.maintenant(fuseau))
    db.commit()
    return f


def _en_cours(patient: Patient) -> Consultation:
    """Brouillon « en cours » : le front l'interroge jusqu'à ce que l'IA ait terminé."""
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
    # Enregistrement fait dans l'application : son consentement a été recueilli au démarrage (vérifié AVANT d'écrire
    # l'audio). Fichier importé : le PDF est créé avec la consultation.
    pdf_consentement = consentement.rattacher(db, doctor, patient, consentement_id) if consentement_id else None
    moment = agenda.maintenant(fuseau)
    ext = os.path.splitext(audio.filename or "")[1].lower()
    if ext not in ALLOWED_AUDIO:
        raise ErreurApi(415, "serveur.format_audio", formats=", ".join(sorted(ALLOWED_AUDIO)))

    settings = get_settings()
    max_mb = settings.max_audio_mb
    limit = max_mb * 1024 * 1024
    # Le worker tourne dans un autre conteneur : l'audio doit être écrit dans un dossier qu'il voit aussi (AUDIO_TMP_DIR).
    # Il y attend chiffré (étape 14.3f2) : le worker ne le déchiffre qu'en mémoire, pour Whisper.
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
        c.warnings = [t("serveur.audio_service_indisponible")]
        db.commit()
        raise ErreurApi(503, "serveur.audio_indisponible") from None
    return c


# ---------- Écoute en direct (étape 13.1b, app/flux.py) ----------

@router.post("/patients/{patient_id}/consultations/direct", status_code=201, response_model=ConsultationOut,
             dependencies=[Depends(generate_limiter)])
def demarrer_direct(patient_id: int, body: DirectIn, db: Session = Depends(get_db),
                    doctor: Doctor = Depends(current_doctor), fuseau: ZoneInfo = Depends(fuseau_medecin)):
    """Clic « Démarrer » : la consultation est créée dès le début de l'enregistrement, « en cours » jusqu'au
    brouillon ; l'audio arrive ensuite par paquets, transcrits au fil de l'eau."""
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
    """Enregistrement pas terminé. Expiré après une longue coupure (13.1c), il se rouvre : rien n'a été effacé, et un
    paquet qui arrive après le retour de veille du PC n'est jamais perdu."""
    if c.status not in ("processing", "error") or c.flux is None or c.flux.termine:
        raise ErreurApi(409, "serveur.direct_termine")
    c.status, c.warnings = "processing", []
    return c.flux


@router.post("/consultations/{cid}/direct/paquets", status_code=202, response_model=PaquetOut)
def recevoir_paquet(cid: int, paquet: UploadFile = File(...),
                    segment: int = Form(..., ge=0, lt=flux.SEGMENT_MAX), numero: int = Form(..., ge=0, lt=flux.PAQUET_MAX),
                    duree_ms: int = Form(0, ge=0, le=flux.DUREE_PAQUET_MAX_MS),
                    db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Paquet de ~30 s envoyé pendant l'enregistrement : rangé (chiffré), puis transcrit dès que possible. Renvoyé
    deux fois (réseau), il n'est gardé qu'une fois. `duree_ms` : sa durée, comptée pour la limite d'1 h (13.1c)."""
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
    except IntegrityError:  # le même paquet reçu deux fois au même instant
        db.rollback()
        return {"recu": False}
    if recu:
        try:
            transcrire_flux_celery.delay(c.id, doctor.id)
        except Exception:  # file d'attente indisponible : le paquet est gardé, le suivant (ou la fin) le reprendra
            log.exception("Impossible de mettre la transcription en direct en file d'attente.")
    db.expire_all()  # notes en direct (13.1d) écrites par la tâche (mode local : dans une autre session, à l'instant)
    return {"recu": recu, "notes": (c.flux.notes if c.flux else None) or []}


@router.post("/consultations/{cid}/direct/reprise", response_model=ConsultationOut)
def reprendre_direct(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """« Reprendre » après une coupure (étape 13.1c) : la MÊME consultation continue avec un nouvel enregistreur, numéro
    `direct.segment`. Le navigateur envoie d'abord les paquets qu'il a gardés de l'ancien (sinon le serveur, voyant
    le nouveau, clôt l'ancien et signale un passage manquant)."""
    c = _get_consultation(db, doctor, cid)
    f = _flux_ouvert(c)
    if f.prochain_segment >= flux.SEGMENT_MAX:
        raise ErreurApi(409, "serveur.direct_trop_de_reprises")
    f.mis_a_jour = datetime.now(UTC)  # le délai d'expiration repart
    audit.log(db, doctor.id, "reprise_direct", "consultation", c.id)
    db.commit()
    db.refresh(c)
    return c


@router.post("/consultations/{cid}/direct/fin", status_code=202, response_model=ConsultationOut)
def terminer_direct(cid: int, body: DirectFinIn | None = None, db: Session = Depends(get_db),
                    doctor: Doctor = Depends(current_doctor)):
    """« Terminer » : le reste est transcrit, puis le brouillon rédigé. Peut être renvoyé si la file d'attente était
    indisponible (rien n'est perdu entre-temps). Sur une consultation en erreur qui a gardé son audio (rédaction
    échouée, worker arrêté, coupure jamais reprise), c'est « Relancer » (étape 13.1c)."""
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
    if body.transcription is not None:
        if c.source != "manuel":  # ce qui a été dit et transcrit ne se réécrit pas ici
            raise ErreurApi(422, "serveur.transcription_non_modifiable")
        c.transcription = body.transcription  # notes du médecin (consultation sans enregistrement, étape 12.4)
    c.compte_rendu = body.compte_rendu.a_enregistrer()  # pas de champ « antécédents » vide
    c.ordonnance = body.ordonnance.model_dump()
    # La validation passe uniquement par POST /consultations/{id}/validate (verrouillage + mémoire patient).
    audit.log(db, doctor.id, "update", "consultation", c.id)
    db.commit()
    return c


@router.post("/consultations/{cid}/modification", response_model=ConsultationOut)
def modify_consultation(cid: int, body: ModificationIn, db: Session = Depends(get_db),
                        doctor: Doctor = Depends(current_doctor)):
    """Corrige une consultation VALIDÉE (étape 12.5, « au cas où l'IA a mal entendu ») : compte-rendu, ordonnance et
    transcription. La version actuelle n'est jamais perdue : elle part dans `versions` avec la date et la raison.
    Un brouillon se modifie directement (PATCH), sans historique."""
    c = _get_consultation(db, doctor, cid)
    if c.status != "validated":
        raise ErreurApi(409, "serveur.modification_brouillon")
    if not body.compte_rendu.motif_consultation.strip():
        raise ErreurApi(422, "serveur.motif_requis")
    compte_rendu = body.compte_rendu.a_enregistrer()
    ordonnance = body.ordonnance.model_dump()
    transcription = c.transcription if body.transcription is None else body.transcription
    if (compte_rendu, ordonnance, transcription) == (c.compte_rendu, c.ordonnance, c.transcription):
        return c  # rien n'a changé : pas de version de plus
    if len(c.versions or []) >= VERSIONS_MAX:
        raise ErreurApi(409, "serveur.versions_max", max=VERSIONS_MAX)
    maintenant = datetime.now(UTC)
    # Nouvelle liste (et non append) : sinon SQLAlchemy ne voit pas la modification de la colonne JSON.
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
    if not (c.compte_rendu or {}).get("motif_consultation", "").strip():  # consultation manuelle laissée vide
        raise ErreurApi(422, "serveur.motif_requis")
    c.status, c.validated_at = "validated", datetime.now(UTC)
    audit.log(db, doctor.id, "validate", "consultation", c.id)
    changements = _mesures_au_dossier(db, doctor, c)
    db.commit()
    c.dossier_mis_a_jour = changements  # pas une colonne : seulement dans cette réponse (le message du médecin)
    return c


def _mesures_au_dossier(db: Session, doctor: Doctor, c: Consultation) -> list[dict]:
    """Poids et taille mesurés pendant la consultation → dossier permanent, à la validation (13.1f2b, choix du
    propriétaire : « l'IA met toute seule le poids et la taille », le médecin a pu les corriger dans le brouillon).
    Jamais à une correction après validation (12.5) : elle remettrait le poids d'une ancienne consultation."""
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
    """Ajoute un complément daté (bouton du médecin ou Jarvis). Renvoie un message d'erreur, ou None si c'est fait.
    Le compte-rendu validé n'est jamais réécrit et un complément ne se modifie ni ne se supprime : une erreur se corrige
    par un nouveau complément (traçabilité du dossier médical)."""
    if c.status != "validated":
        return t("serveur.complement_brouillon")
    if len(c.complements or []) >= COMPLEMENTS_MAX:
        return t("serveur.complements_max", max=COMPLEMENTS_MAX)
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
    return reponse_pdf(db, doctor, _get_consultation(db, doctor, cid), kind)


def reponse_pdf(db: Session, doctor: Doctor, c: Consultation, kind: str) -> Response:
    """PDF du compte-rendu ou de l'ordonnance, seulement pour une consultation validée ; journalisé. Partagé avec
    l'espace « Archives » (étape 12.13)."""
    if c.status != "validated":
        raise ErreurApi(409, "serveur.pdf_non_valide")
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