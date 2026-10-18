"""Route de Zikaron, l'agent des archives (étape 12.14) : `POST /api/archives/zikaron`.

La logique est dans `app/zikaron.py`."""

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

# Chaque message coûte au moins un appel à Claude : même plafond que Jarvis.
zikaron_limiter = RateLimiter(30, 60)


class ZikaronRequest(BaseModel):
    """Seul ce que le médecin écrit vient du navigateur ; tout ce que Zikaron lit est relu en base."""

    message: str = Field(max_length=4000)
    history: list[ChatMessage] = Field(default=[], max_length=40)
    fuseau: str | None = Field(default=None, max_length=64)  # « le jeudi 11 » : jour chez le médecin


@router.post("/zikaron", dependencies=[Depends(zikaron_limiter)])
def demander_a_zikaron(req: ZikaronRequest, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    fuseau = fuseau_medecin(req.fuseau)  # fuseau inconnu : 422, avant tout appel à Claude
    try:
        return zikaron.demander(req.message, db, doctor, req.history, fuseau)
    except Exception:
        # Le détail technique reste dans les logs du serveur, jamais dans la réponse au navigateur.
        log.exception("Erreur inattendue de Zikaron.")
        db.rollback()
        raise ErreurApi(500, "serveur.zikaron_erreur") from None
