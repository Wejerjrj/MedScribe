"""Page publique de prise de rendez-vous (étape 16.7 ; règles : app/prise_rdv.py).

16.7a : réglages du médecin (lire, enregistrer, changer de lien)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app import audit, prise_rdv
from app.config import get_settings
from app.database import get_db
from app.i18n import t
from app.models import Doctor, PageRendezVous
from app.security import current_doctor

router = APIRouter(tags=["prise-rdv"])


class PageRdvIn(BaseModel):
    active: bool
    horaires: dict[str, list[list[str]]]
    duree_minutes: int
    horizon_jours: int = Field(ge=1, le=90)
    delai_heures: int = Field(ge=0, le=72)
    message: str = Field(default="", max_length=300)

    @field_validator("duree_minutes")
    @classmethod
    def _duree(cls, v: int) -> int:
        if v not in prise_rdv.DUREES:
            raise ValueError(t("serveur.prise_rdv_duree"))
        return v

    @field_validator("horaires")
    @classmethod
    def _horaires(cls, v: dict) -> dict:
        if set(v) - set(prise_rdv.JOURS):
            raise ValueError(t("serveur.prise_rdv_horaires"))
        try:
            return {j: prise_rdv.plages_valides(v.get(j) or []) for j in prise_rdv.JOURS}
        except ValueError:
            raise ValueError(t("serveur.prise_rdv_horaires")) from None

    @field_validator("message")
    @classmethod
    def _message(cls, v: str) -> str:
        return " ".join(v.split())


class PageRdvOut(BaseModel):
    active: bool
    lien: str
    url: str
    horaires: dict[str, list[list[str]]]
    duree_minutes: int
    horizon_jours: int
    delai_heures: int
    message: str


def _sortie(page: PageRendezVous) -> PageRdvOut:
    return PageRdvOut(active=page.active, lien=page.lien, url=f"{get_settings().app_base_url.rstrip('/')}/rdv/{page.lien}",
                      horaires={j: page.horaires.get(j, []) for j in prise_rdv.JOURS},
                      duree_minutes=page.duree_minutes, horizon_jours=page.horizon_jours,
                      delai_heures=page.delai_heures, message=page.message or "")


@router.get("/api/prise-rdv", response_model=PageRdvOut)
def lire(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    page = prise_rdv.page_de(db, doctor)
    db.commit()
    return _sortie(page)


@router.put("/api/prise-rdv", response_model=PageRdvOut)
def enregistrer(body: PageRdvIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    page = prise_rdv.page_de(db, doctor)
    page.active, page.horaires = body.active, body.horaires
    page.duree_minutes, page.horizon_jours, page.delai_heures = body.duree_minutes, body.horizon_jours, body.delai_heures
    page.message = body.message or None
    audit.log(db, doctor.id, "prise_rdv_reglages", "page_rdv", page.id)
    db.commit()
    return _sortie(page)


@router.post("/api/prise-rdv/nouveau-lien", response_model=PageRdvOut)
def changer_de_lien(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """L'ancien lien ne mène plus à rien (même réponse qu'un lien qui n'a jamais existé)."""
    page = prise_rdv.page_de(db, doctor)
    page.lien = prise_rdv.nouveau_lien()
    audit.log(db, doctor.id, "prise_rdv_nouveau_lien", "page_rdv", page.id)
    db.commit()
    return _sortie(page)
