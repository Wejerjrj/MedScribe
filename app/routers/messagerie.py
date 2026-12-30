"""The doctor's MedScribe mailbox: choice of their address and entry point through which the e-mail provider delivers each
received message (step 16.5c, checks: app/courriels.py); "Mailbox" screen (step 16.5d): list, read, reply, attach to a
patient, open the attachments or file them in the received documents.

An e-mail of another doctor, of an archived patient or non-existent gives the same 404. Reading an e-mail marks it read
and is logged (without content); opening an attachment too. Attachments are served as downloads (`attachment`, `nosniff`)
with the type established on reception from the content."""

import json
import logging
import re
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app import audit, courriels, documents, fichiers, push, ses_reception
from app.config import get_settings
from app.database import SessionLocal, get_db
from app.i18n import ErreurApi
from app.models import AdresseMessagerie, Courriel, Doctor, Patient, PieceJointeCourriel
from app.routers.patients import get_patient_or_404, patients_par_email
from app.schemas import (
    CourrielDetail,
    DocumentOut,
    ListeCourriels,
    PatientCourriel,
    RattacherIn,
    ReponseIn,
)
from app.security import RateLimiter, current_doctor, generate_limiter

log = logging.getLogger("medscribe.courriels")
router = APIRouter(prefix="/api", tags=["messagerie"])
# The provider sends from few addresses; beyond this, it is a stranger trying signatures.
entrant_limiter = RateLimiter(300, 60)


class AliasIn(BaseModel):
    alias: str = Field(max_length=100)


@router.get("/messagerie/adresse")
def mon_adresse(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    return courriels.adresse_de(db, doctor)


@router.put("/messagerie/adresse")
def choisir_adresse(body: AliasIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """New address: the old one receives nothing any more, but stays the doctor's (never given to someone else)."""
    try:
        alias = courriels.alias_propre(body.alias)
    except ValueError:
        raise ErreurApi(422, "serveur.alias_invalide") from None
    existante = db.scalars(select(AdresseMessagerie).where(AdresseMessagerie.alias == alias)).first()
    if existante is not None and existante.doctor_id != doctor.id:
        raise ErreurApi(409, "serveur.alias_pris")
    for a in db.scalars(select(AdresseMessagerie).where(AdresseMessagerie.doctor_id == doctor.id,
                                                        AdresseMessagerie.active.is_(True))):
        a.active = False
    if existante is not None:
        existante.active = True
    else:
        db.add(AdresseMessagerie(doctor_id=doctor.id, alias=alias))
    audit.log(db, doctor.id, "messagerie_adresse", "doctor", doctor.id)
    try:
        db.commit()
    except IntegrityError:  # another doctor took it at the same moment
        db.rollback()
        raise ErreurApi(409, "serveur.alias_pris") from None
    return courriels.adresse_de(db, doctor)


# ---------- Écran « Messagerie » (16.5d) ----------

Dossier = Literal["recus", "non_lus", "patients", "inconnus", "indesirables", "envoyes"]
EXTRAIT = 160


def _visibles(doctor: Doctor) -> tuple:
    """Their e-mails, except those of an archived patient (hidden with them, like their files)."""
    archives = select(Patient.id).where(Patient.doctor_id == doctor.id, Patient.archived_at.is_not(None))
    return (Courriel.doctor_id == doctor.id,
            or_(Courriel.patient_id.is_(None), Courriel.patient_id.not_in(archives)))


def _courriel(db: Session, doctor: Doctor, courriel_id: int) -> Courriel:
    c = db.scalars(select(Courriel).where(Courriel.id == courriel_id, *_visibles(doctor))).first()
    if c is None:
        raise ErreurApi(404, "serveur.courriel_introuvable")
    return c


def _resume(c: Courriel) -> dict:
    return {"id": c.id, "sens": c.sens, "expediteur": c.expediteur, "expediteur_nom": c.expediteur_nom,
            "destinataire": c.destinataire, "sujet": c.sujet,
            "extrait": re.sub(r"\s+", " ", c.texte).strip()[:EXTRAIT], "recu_le": c.recu_le, "lu": c.lu_le is not None,
            "expediteur_verifie": c.expediteur_verifie, "indesirable": c.indesirable, "nb_pieces": len(c.pieces),
            "alertes": c.alertes or [], "envoi": c.envoi, "genre": c.genre,
            "patient": PatientCourriel.model_validate(c.patient) if c.patient is not None else None}


def _detail(db: Session, doctor: Doctor, c: Courriel) -> CourrielDetail:
    possibles = [p for p in patients_par_email(db, doctor.id, c.expediteur) if p.archived_at is None] \
        if c.sens == "recu" and c.expediteur_verifie and not c.indesirable else []
    reponses = db.scalars(select(Courriel).where(Courriel.reponse_a_id == c.id, *_visibles(doctor))
                          .order_by(Courriel.recu_le, Courriel.id)).all()
    return CourrielDetail.model_validate({
        **_resume(c), "texte": c.texte, "reponse_a_id": c.reponse_a_id,
        "pieces": [{"id": p.id, "nom": p.nom, "type_mime": p.type_mime, "taille": p.taille, "fichier_id": p.fichier_id}
                   for p in c.pieces],
        "patients_possibles": [PatientCourriel.model_validate(p) for p in possibles],
        "reponses": [_resume(r) for r in reponses]})


# E-mails sent automatically (reminders, codes and confirmations of the booking page): kept (proof, export), never shown:
# "everything happens in the background, the site must see nothing" (owner, step 12.2, for the reminders).
AUTOMATIQUES = ("rappel_rdv", "rdv_en_ligne")


def _dossier(dossier: str) -> tuple:
    recus = (Courriel.sens == "recu", Courriel.indesirable.is_(False))
    return {"recus": recus, "non_lus": (*recus, Courriel.lu_le.is_(None)),
            "patients": (*recus, Courriel.patient_id.is_not(None)), "inconnus": (*recus, Courriel.patient_id.is_(None)),
            "indesirables": (Courriel.sens == "recu", Courriel.indesirable.is_(True)),
            "envoyes": (Courriel.sens == "envoye",
                        or_(Courriel.genre.is_(None), Courriel.genre.not_in(AUTOMATIQUES)))}[dossier]


def _compter(db: Session, doctor: Doctor, *conditions) -> int:
    return db.scalar(select(func.count(Courriel.id)).where(*_visibles(doctor), *conditions)) or 0


@router.get("/messagerie", response_model=ListeCourriels)
def lister(dossier: Dossier = "recus", patient_id: int | None = None, limite: int = Query(30, ge=1, le=100),
           decalage: int = Query(0, ge=0), db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """From the newest to the oldest. The counters are those of the whole mailbox (menu badge)."""
    conditions = _dossier(dossier)
    if patient_id is not None:
        conditions = (*conditions, Courriel.patient_id == patient_id)
    lignes = db.scalars(select(Courriel).where(*_visibles(doctor), *conditions).options(
        selectinload(Courriel.pieces), selectinload(Courriel.patient))
        .order_by(Courriel.recu_le.desc(), Courriel.id.desc()).limit(limite).offset(decalage)).all()
    return {"courriels": [_resume(c) for c in lignes], "total": _compter(db, doctor, *conditions),
            "compteurs": {"non_lus": _compter(db, doctor, *_dossier("non_lus")),
                          "inconnus": _compter(db, doctor, *_dossier("inconnus")),
                          "indesirables": _compter(db, doctor, *_dossier("indesirables"))}}


@router.get("/messagerie/{courriel_id}", response_model=CourrielDetail)
def lire(courriel_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Opening an e-mail marks it read. A message sent by the doctor is read automatically."""
    c = _courriel(db, doctor, courriel_id)
    if c.lu_le is None:
        c.lu_le = datetime.now(UTC)
    audit.log(db, doctor.id, "courriel_lecture", "courriel", c.id)
    db.commit()
    return _detail(db, doctor, c)


@router.post("/messagerie/{courriel_id}/non-lu", status_code=204)
def marquer_non_lu(courriel_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _courriel(db, doctor, courriel_id)
    if c.sens == "recu":
        c.lu_le = None
        db.commit()


@router.put("/messagerie/{courriel_id}/patient", response_model=CourrielDetail)
def rattacher(courriel_id: int, body: RattacherIn, db: Session = Depends(get_db),
              doctor: Doctor = Depends(current_doctor)):
    """The doctor chooses the patient of an e-mail (a family sharing an address, a patient writing from another address)
    or detaches it. Never a spam message or a reply (it follows the e-mail it answers)."""
    c = _courriel(db, doctor, courriel_id)
    if c.sens != "recu":
        raise ErreurApi(409, "serveur.courriel_pas_recu")
    if c.indesirable:
        raise ErreurApi(409, "serveur.courriel_indesirable")
    patient = get_patient_or_404(db, doctor, body.patient_id) if body.patient_id is not None else None
    c.patient_id = patient.id if patient else None
    for reponse in db.scalars(select(Courriel).where(Courriel.reponse_a_id == c.id)):
        reponse.patient_id = c.patient_id
    audit.log(db, doctor.id, "courriel_rattache", "courriel", c.id)
    db.commit()
    db.refresh(c)
    return _detail(db, doctor, c)


@router.post("/messagerie/{courriel_id}/reponse", status_code=201, response_model=CourrielDetail)
def repondre(courriel_id: int, body: ReponseIn, db: Session = Depends(get_db),
             doctor: Doctor = Depends(current_doctor)):
    """Reply as text (rules: `courriels.repondre`). For now simulated: nothing goes out (step 16.5e)."""
    reponse = courriels.repondre(db, doctor, _courriel(db, doctor, courriel_id), body.texte)
    db.commit()
    return _detail(db, doctor, reponse)


def _piece(db: Session, doctor: Doctor, courriel_id: int, piece_id: int) -> tuple[Courriel, PieceJointeCourriel]:
    c = _courriel(db, doctor, courriel_id)
    piece = db.get(PieceJointeCourriel, piece_id)
    if piece is None or piece.courriel_id != c.id:
        raise ErreurApi(404, "serveur.courriel_introuvable")
    return c, piece


@router.get("/messagerie/{courriel_id}/pieces/{piece_id}")
def ouvrir_piece(courriel_id: int, piece_id: int, db: Session = Depends(get_db),
                 doctor: Doctor = Depends(current_doctor)):
    """The attachment (PDF, JPEG or PNG checked on reception), as a download: never shown in the page."""
    _, piece = _piece(db, doctor, courriel_id, piece_id)
    audit.log(db, doctor.id, "courriel_piece_lecture", "piece_courriel", piece.id)
    db.commit()
    return Response(piece.contenu, media_type=piece.type_mime, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(piece.nom)}", "X-Content-Type-Options": "nosniff"})


@router.post("/messagerie/{courriel_id}/pieces/{piece_id}/document", status_code=201, response_model=DocumentOut,
             dependencies=[Depends(generate_limiter)])
def verser_aux_documents(courriel_id: int, piece_id: int, db: Session = Depends(get_db),
                         doctor: Doctor = Depends(current_doctor)):
    """A PDF from an e-mail attached to a patient becomes a "received document" to review (step 11.10): read by the AI,
    nothing enters the record without the doctor's validation."""
    c, piece = _piece(db, doctor, courriel_id, piece_id)
    if c.patient is None:
        raise ErreurApi(409, "serveur.courriel_sans_patient")
    if piece.type_mime != "application/pdf":
        raise ErreurApi(409, "serveur.piece_pas_pdf")
    if piece.fichier_id is not None:
        raise ErreurApi(409, "serveur.piece_deja_ajoutee")
    contenu, nom, patient = piece.contenu, piece.nom, c.patient
    lecture = documents.analyser(contenu, patient, doctor.langue)  # l'IA peut prendre une minute
    try:
        f = fichiers.enregistrer(db, doctor.id, patient, contenu, nom, "document")
    except fichiers.FichierInvalide as e:
        raise ErreurApi(422, "serveur.piece_refusee", raison=str(e)) from None
    f.analyse = lecture.analyse.model_dump(mode="json")
    f.alertes = lecture.alertes
    f.model, f.prompt_version = lecture.model, lecture.prompt_version
    piece.fichier_id = f.id
    audit.log(db, doctor.id, "document_analyse", "fichier", f.id)
    db.commit()
    return f


# ---------- Provider entry point (16.5c) ----------

def _traiter(entrant: courriels.CourrielEntrant) -> dict:
    with SessionLocal() as db:
        r = courriels.recevoir(db, entrant)
        db.commit()
    for doctor_id in r.a_prevenir:
        push.prevenir(doctor_id, "courriel")  # 18.7g, after the commit
    return {"livres": r.livres, "doublons": r.doublons, "refus": r.refus}


SNS_MAX = 300 * 1024  # SNS caps its messages at 256 KB


def _traiter_ses(message: dict) -> dict:
    """SNS notification ALREADY verified (signature, topic, age). Blocking (AWS, database): to run outside the loop."""
    genre = message["Type"]
    if genre == "SubscriptionConfirmation":
        ses_reception.confirmer_abonnement(message)
        return {"abonnement": "confirme"}
    if genre != "Notification":
        log.warning("Abonnement SNS annulé côté AWS : les e-mails n'arriveront plus.")
        return {}
    notif = ses_reception.lire_notification(message["Message"])
    if notif is None:
        return {"ignore": True}
    try:
        brut = ses_reception.lire_objet(notif.cle)
    except ses_reception.ObjetAbsent:  # already handled then erased (AWS sometimes sends the same notification again)
        return {"livres": 0, "doublons": 0, "refus": [], "absent": True}
    except ses_reception.ObjetTropGros:
        ses_reception.effacer_objet(notif.cle)
        return {"livres": 0, "doublons": 0, "refus": ["trop_gros"]}
    entrant = ses_reception.courriel_depuis_mime(notif, brut)
    resultat = _traiter(entrant) if entrant is not None else {"livres": 0, "doublons": 0, "refus": ["illisible"]}
    ses_reception.effacer_objet(notif.cle)  # the e-mail is with us (or refused): nothing left to keep at AWS
    return resultat


async def _entrant_ses(request: Request) -> dict:
    corps = bytearray()
    async for morceau in request.stream():  # SNS sends JSON declared as "text/plain"
        corps += morceau
        if len(corps) > SNS_MAX:
            raise ErreurApi(413, "serveur.courriel_trop_gros")
    try:
        message = json.loads(bytes(corps))
    except ValueError:
        raise ErreurApi(400, "serveur.courriel_illisible") from None
    if not isinstance(message, dict):
        raise ErreurApi(400, "serveur.courriel_illisible")

    def traiter() -> dict:
        ses_reception.verifier_sns(message)
        return _traiter_ses(message)

    try:
        return await run_in_threadpool(traiter)
    except ses_reception.SnsInvalide as e:
        log.warning("Notification SNS refusée (%s).", e)
        raise ErreurApi(401, "serveur.signature_invalide") from None
    except ses_reception.NotificationRefusee as e:
        log.warning("Notification SES refusée (%s).", e)
        raise ErreurApi(400, "serveur.courriel_illisible") from None
    except ses_reception.AwsIndisponible as e:
        log.warning("AWS indisponible : %s", e)
        raise HTTPException(502) from None  # AWS will retry; the e-mail stays in the bucket


@router.post("/courriels/entrant", include_in_schema=False, dependencies=[Depends(entrant_limiter)])
async def courriel_entrant(request: Request):
    """Provider notification: refused without a valid signature (401), too big (413) or unreadable (400).
    An e-mail refused by the checks still answers 200 (otherwise the provider would send it again endlessly).
    In simulation, this address does not exist (404). "ses" mode (16.5h): SNS notification signed by AWS."""
    s = get_settings()
    if s.courriel_backend == "ses":
        return await _entrant_ses(request)
    if s.courriel_backend != "webhook" or not s.courriel_secret:
        raise HTTPException(404)
    limite = s.courriel_max_mb * 1024 * 1024
    if int(request.headers.get("content-length") or 0) > limite:
        raise ErreurApi(413, "serveur.courriel_trop_gros")
    corps = bytearray()
    async for morceau in request.stream():
        corps += morceau
        if len(corps) > limite:
            raise ErreurApi(413, "serveur.courriel_trop_gros")
    corps = bytes(corps)
    if not courriels.signature_valide(corps, request.headers.get("x-medscribe-signature"), s.courriel_secret):
        log.warning("Notification d'e-mail refusée : signature absente, fausse ou trop ancienne.")
        raise ErreurApi(401, "serveur.signature_invalide")
    try:
        entrant = courriels.CourrielEntrant.model_validate_json(corps)
    except ValidationError:
        raise ErreurApi(400, "serveur.courriel_illisible") from None
    return await run_in_threadpool(_traiter, entrant)
