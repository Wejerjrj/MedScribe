"""Subscription of a doctor's device to notifications (step 18.7g, app/push.py): the server's public key, subscribe,
unsubscribe. The address given by the browser is kept only if it leads to a known notification service (the server will
never call another machine)."""

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import audit, push
from app.database import get_db
from app.i18n import ErreurApi
from app.models import AbonnementPush, Doctor
from app.security import current_doctor

router = APIRouter(prefix="/api/push", tags=["notifications"])


class ClesIn(BaseModel):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=50)


class AbonnementIn(BaseModel):
    """What `PushSubscription.toJSON()` returns in the browser (the rest is ignored)."""

    endpoint: str = Field(max_length=1000)
    keys: ClesIn


class DesabonnementIn(BaseModel):
    endpoint: str = Field(max_length=1000)


@router.get("/cle")
def cle(doctor: Doctor = Depends(current_doctor)):
    return {"cle": push.cle_publique()}


@router.post("/abonnements", status_code=204)
def abonner(body: AbonnementIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    if not push.cle_publique():
        raise ErreurApi(404, "serveur.push_coupe")
    if not push.adresse_permise(body.endpoint) or not push.cles_valides(body.keys.p256dh, body.keys.auth):
        raise ErreurApi(422, "serveur.push_invalide")
    empreinte = push.empreinte(body.endpoint)
    a = db.query(AbonnementPush).filter_by(empreinte=empreinte).first()
    if a is None:
        # Too many devices: the oldest is forgotten (a replaced phone does not always unsubscribe).
        anciens = (db.query(AbonnementPush).filter_by(doctor_id=doctor.id)
                   .order_by(AbonnementPush.created_at.desc(), AbonnementPush.id.desc()).all())
        for vieux in anciens[push.ABONNEMENTS_MAX - 1:]:
            db.delete(vieux)
        a = AbonnementPush(endpoint=body.endpoint, empreinte=empreinte)
        db.add(a)
    # The same device taken over by another doctor (shared computer): it now warns only that one.
    a.doctor_id, a.p256dh, a.auth = doctor.id, body.keys.p256dh, body.keys.auth
    db.flush()
    audit.log(db, doctor.id, "push_abonnement", "abonnement_push", a.id)
    db.commit()
    return Response(status_code=204)


@router.delete("/abonnements", status_code=204)
def desabonner(body: DesabonnementIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    a = db.query(AbonnementPush).filter_by(empreinte=push.empreinte(body.endpoint), doctor_id=doctor.id).first()
    if a is not None:
        audit.log(db, doctor.id, "push_desabonnement", "abonnement_push", a.id)
        db.delete(a)
        db.commit()
    return Response(status_code=204)
