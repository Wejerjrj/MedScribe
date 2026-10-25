"""Page publique de prise de rendez-vous (étape 16.7 ; règles : app/prise_rdv.py).

16.7a : réglages du médecin (lire, enregistrer, changer de lien).
16.7b : API publique des créneaux libres (sans compte) : le nom du médecin, son adresse, son message, et des HEURES ;
jamais un nom de patient ni un rendez-vous. Lien inconnu, ancien ou page éteinte : la même réponse 404."""

from datetime import UTC
from itertools import groupby

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, prise_rdv
from app.config import get_settings
from app.database import get_db
from app.i18n import ErreurApi, t
from app.models import Doctor, PageRendezVous
from app.security import RateLimiter, current_doctor

router = APIRouter(tags=["prise-rdv"])
LIEN_MAX = 32
etat_limiter = RateLimiter(120, 15 * 60, nom="prise_rdv_page")  # par adresse IP, toutes pages confondues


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


# ---------- Public (16.7b) ----------

def page_publique(db: Session, lien: str) -> tuple[PageRendezVous, Doctor]:
    """La page ACTIVE de ce lien ; sinon 404 (inconnu, ancien ou éteint : même réponse)."""
    page = None
    if 0 < len(lien) <= LIEN_MAX:
        page = db.scalars(select(PageRendezVous).where(PageRendezVous.lien == lien)).first()
    if page is None or not page.active:
        raise ErreurApi(404, "serveur.prise_rdv_indisponible")
    return page, db.get(Doctor, page.doctor_id)


@router.get("/api/public/rdv/{lien}", include_in_schema=False, dependencies=[Depends(etat_limiter)])
def creneaux_publics(lien: str, db: Session = Depends(get_db)):
    from app.routers import agenda

    page, doctor = page_publique(db, lien)
    libres = prise_rdv.creneaux_libres(db, page, doctor, agenda.maintenant(UTC))
    ville = " ".join(x for x in (doctor.code_postal, doctor.ville) if x)
    jours = [{"date": jour.isoformat(), "creneaux": [{"heure": f"{c:%H:%M}", "debut": c.isoformat()} for c in groupe]}
             for jour, groupe in groupby(libres, key=lambda c: c.date())]
    return JSONResponse({"medecin": doctor.full_name, "specialite": doctor.specialty,
                         "adresse": ", ".join(x for x in (doctor.adresse_cabinet, ville) if x),
                         "telephone": doctor.telephone, "message": page.message or "", "langue": doctor.langue,
                         "duree_minutes": page.duree_minutes, "jours": jours})
