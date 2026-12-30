"""Route of Zikaron, the archives agent (step 12.14): `POST /api/archives/zikaron`.

The logic is in `app/zikaron.py`."""

import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import zikaron
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Doctor
from app.routers.agenda import fuseau_medecin
from app.routers.copilot import ChatMessage
from app.security import RateLimiter, current_doctor

log = logging.getLogger("medscribe.zikaron")
router = APIRouter(prefix="/api/archives", tags=["archives"])

# Every message costs at least one call to Claude: same cap as Jarvis.
zikaron_limiter = RateLimiter(30, 60)


class ZikaronRequest(BaseModel):
    """Only what the doctor writes comes from the browser; everything Zikaron reads is re-read from the database."""

    message: str = Field(max_length=4000)
    history: list[ChatMessage] = Field(default=[], max_length=40)
    fuseau: str | None = Field(default=None, max_length=64)  # "Thursday the 11th": day at the doctor's


@router.post("/zikaron", dependencies=[Depends(zikaron_limiter)])
def demander_a_zikaron(req: ZikaronRequest, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    fuseau = fuseau_medecin(req.fuseau)  # unknown time zone: 422, before any call to Claude
    try:
        return zikaron.demander(req.message, db, doctor, req.history, fuseau)
    except Exception:
        # The technical detail stays in the server logs, never in the answer to the browser.
        log.exception("Erreur inattendue de Zikaron.")
        db.rollback()
        raise ErreurApi(500, "serveur.zikaron_erreur") from None
