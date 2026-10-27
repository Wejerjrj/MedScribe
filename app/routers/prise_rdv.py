"""Page publique de prise de rendez-vous (étape 16.7 ; règles : app/prise_rdv.py).

16.7a : réglages du médecin (lire, enregistrer, changer de lien).
16.7b : API publique des créneaux libres (sans compte) : le nom du médecin, son adresse, son message, et des HEURES ;
jamais un nom de patient ni un rendez-vous. Lien inconnu, ancien ou page éteinte : la même réponse 404.
16.7c : demande (code envoyé, créneau tenu), confirmation par le code, annulation par le lien reçu ; pages publiques
`/rdv/<lien>` et `/rdv/annuler/<jeton>` (une seule page, `static/rdv.html`)."""

from datetime import UTC, datetime, timedelta
from itertools import groupby
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, couleurs, prise_rdv, push
from app.config import get_settings
from app.database import en_utc, get_db
from app.i18n import ErreurApi, t
from app.langues import LANGUE_DEFAUT, LANGUES
from app.models import Doctor, PageRendezVous
from app.schemas import EMAIL_PATIENT_RE
from app.security import RateLimiter, current_doctor

router = APIRouter(tags=["prise-rdv"])
LIEN_MAX = 32
PAGE = Path(__file__).resolve().parent.parent / "static" / "rdv.html"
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
    maintenant = agenda.maintenant(UTC)
    libres = prise_rdv.creneaux_libres(db, page, doctor, maintenant)
    # Bornes du calendrier (17.2) : le jour du CABINET, pas celui du téléphone du patient (autre fuseau possible).
    aujourd_hui = maintenant.astimezone(prise_rdv.fuseau_du_cabinet(doctor)).date()
    ville = " ".join(x for x in (doctor.code_postal, doctor.ville) if x)
    jours = [{"date": jour.isoformat(), "creneaux": [{"heure": f"{c:%H:%M}", "debut": c.isoformat()} for c in groupe]}
             for jour, groupe in groupby(libres, key=lambda c: c.date())]
    return JSONResponse({"medecin": doctor.full_name, "specialite": doctor.specialty,
                         "adresse": ", ".join(x for x in (doctor.adresse_cabinet, ville) if x),
                         "telephone": doctor.telephone, "message": page.message or "", "langue": doctor.langue,
                         "duree_minutes": page.duree_minutes, "jours": jours, "aujourdhui": aujourd_hui.isoformat(),
                         "dernier_jour": (aujourd_hui + timedelta(days=page.horizon_jours)).isoformat(),
                         "canaux": prise_rdv.canaux(db, doctor), "couleurs": couleurs_de_la_page(doctor)},
                        headers={"Cache-Control": "no-store"})


def couleurs_de_la_page(doctor: Doctor) -> dict | None:
    """20.4 : la couleur choisie par le médecin (lisible, `couleurs.palette`), aux noms des variables de
    `document.css` ; None = les couleurs d'origine de la page."""
    if doctor.couleur is None:
        return None
    p = couleurs.palette(doctor.couleur)
    return {theme: {"accent": p[theme]["accent"], "accent-texte": p[theme]["accent-ink"]} for theme in ("clair", "sombre")}


# ---------- Réserver (16.7c) ----------

class DemandeIn(BaseModel):
    debut: datetime
    prenom: str = Field(min_length=1, max_length=100)
    nom: str = Field(min_length=1, max_length=100)
    telephone: str = Field(max_length=30)
    email: str = Field(default="", max_length=254)
    canal: Literal["sms", "email"] = "sms"
    site_web: str = Field(default="", max_length=500)  # champ caché : seul un robot le remplit
    langue: str = Field(default="he", max_length=5)

    @field_validator("prenom", "nom")
    @classmethod
    def _nom(cls, v: str) -> str:
        v = " ".join("".join(c for c in v if c.isprintable()).split())
        if not v:
            raise ValueError("vide")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = (v or "").strip().lower()
        if v and not EMAIL_PATIENT_RE.fullmatch(v):
            raise ValueError(t("serveur.email_invalide"))
        return v

    @field_validator("langue")
    @classmethod
    def _langue(cls, v: str) -> str:
        return v if v in LANGUES else LANGUE_DEFAUT

    @model_validator(mode="after")
    def _canal(self):
        if self.canal == "email" and not self.email:
            raise ValueError(t("serveur.prise_rdv_email_requis"))
        return self


class CodeIn(BaseModel):
    code: str = Field(max_length=12)


demande_limiter = RateLimiter(10, 60 * 60, nom="prise_rdv_demande")  # par adresse IP, toutes pages confondues
code_limiter = RateLimiter(30, 60 * 60, nom="prise_rdv_code")
annulation_limiter = RateLimiter(30, 60 * 60, nom="prise_rdv_annulation")


def _refus(e: ErreurApi, langue: str) -> JSONResponse:
    corps = {"detail": t(e.code, langue), "code": e.code}
    if getattr(e, "essais_restants", None) is not None:
        corps["essais_restants"] = e.essais_restants
    return JSONResponse(corps, status_code=e.status_code)


@router.post("/api/public/rdv/{lien}/demandes", status_code=201, include_in_schema=False,
             dependencies=[Depends(demande_limiter)])
def demander(lien: str, body: DemandeIn, db: Session = Depends(get_db)):
    page, doctor = page_publique(db, lien)
    if body.site_web:
        raise ErreurApi(400, "serveur.prise_rdv_refusee")
    demande, jeton, code = prise_rdv.demander(db, page, doctor, debut=body.debut, prenom=body.prenom, nom=body.nom,
                                              telephone=body.telephone, email=body.email or None, canal=body.canal,
                                              langue=body.langue)
    db.commit()
    reponse = {"jeton": jeton, "canal": demande.canal, "expire_le": en_utc(demande.expire_le).isoformat()}
    if get_settings().demo_mode:  # démo publique, données fictives : aucun SMS ne part, le code s'affiche
        reponse["code_demo"] = code
    return JSONResponse(reponse, status_code=201)


@router.post("/api/public/rdv/{lien}/demandes/{jeton}/confirmer", status_code=201, include_in_schema=False,
             dependencies=[Depends(code_limiter)])
def confirmer(lien: str, jeton: str, body: CodeIn, db: Session = Depends(get_db)):
    page, doctor = page_publique(db, lien)
    try:
        rdv = prise_rdv.confirmer(db, page, doctor, jeton, body.code)
    except prise_rdv.Refus as e:
        db.commit()  # l'essai faux est compté
        return _refus(e, doctor.langue)
    db.commit()
    push.prevenir(doctor.id, "rdv")  # 18.7g
    debut = en_utc(rdv.debut).astimezone(prise_rdv.fuseau_du_cabinet(doctor))
    return JSONResponse({"debut": debut.isoformat(), "duree_minutes": rdv.duree_minutes}, status_code=201)


@router.get("/api/public/rdv-annulation/{jeton}", include_in_schema=False, dependencies=[Depends(annulation_limiter)])
def rdv_a_annuler(jeton: str, db: Session = Depends(get_db)):
    """L'heure du rendez-vous et le médecin, rien d'autre (le lien circule dans un SMS ou un e-mail)."""
    rdv, doctor, annulable = prise_rdv.rdv_a_annuler(db, jeton)
    debut = en_utc(rdv.debut).astimezone(prise_rdv.fuseau_du_cabinet(doctor))
    return {"debut": debut.isoformat(), "medecin": doctor.full_name, "telephone": doctor.telephone,
            "langue": doctor.langue, "annulable": annulable, "couleurs": couleurs_de_la_page(doctor)}


@router.post("/api/public/rdv-annulation/{jeton}", include_in_schema=False, dependencies=[Depends(annulation_limiter)])
def annuler(jeton: str, db: Session = Depends(get_db)):
    prise_rdv.annuler(db, jeton)
    db.commit()
    return {"annule": True}


@router.get("/rdv/{lien}", include_in_schema=False)
@router.get("/rdv/annuler/{jeton}", include_in_schema=False)
def page_patient():
    """Même page pour tous les liens : elle lit l'adresse et demande le reste à l'API."""
    return FileResponse(PAGE, media_type="text/html", headers={"Cache-Control": "no-store"})
