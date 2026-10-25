"""Boîte MedScribe du médecin (étape 16.5c) : choix de son adresse, et point d'entrée par lequel le fournisseur
d'e-mails remet chaque message reçu (contrôles : app/courriels.py)."""

import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app import audit, courriels
from app.config import get_settings
from app.database import SessionLocal, get_db
from app.i18n import ErreurApi
from app.models import AdresseMessagerie, Doctor
from app.security import RateLimiter, current_doctor

log = logging.getLogger("medscribe.courriels")
router = APIRouter(prefix="/api", tags=["messagerie"])
# Le fournisseur envoie depuis peu d'adresses ; au-delà, c'est un inconnu qui essaie des signatures.
entrant_limiter = RateLimiter(300, 60)


class AliasIn(BaseModel):
    alias: str = Field(max_length=100)


@router.get("/messagerie/adresse")
def mon_adresse(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    return courriels.adresse_de(db, doctor)


@router.put("/messagerie/adresse")
def choisir_adresse(body: AliasIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Nouvelle adresse : l'ancienne ne reçoit plus rien, mais reste au médecin (jamais redonnée à un autre)."""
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
    except IntegrityError:  # un autre médecin l'a prise au même instant
        db.rollback()
        raise ErreurApi(409, "serveur.alias_pris") from None
    return courriels.adresse_de(db, doctor)


def _traiter(entrant: courriels.CourrielEntrant) -> dict:
    with SessionLocal() as db:
        r = courriels.recevoir(db, entrant)
        db.commit()
    return {"livres": r.livres, "doublons": r.doublons, "refus": r.refus}


@router.post("/courriels/entrant", include_in_schema=False, dependencies=[Depends(entrant_limiter)])
async def courriel_entrant(request: Request):
    """Notification du fournisseur : refusée sans signature valable (401), trop grosse (413) ou illisible (400).
    Un e-mail refusé par les contrôles répond quand même 200 (sinon le fournisseur le renverrait sans fin).
    En simulation, cette adresse n'existe pas (404)."""
    s = get_settings()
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
