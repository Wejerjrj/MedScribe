"""PDF d'une consultation validée remis au patient par un lien sécurisé (étape 16.5e3 ; règles : app/liens.py).

Côté médecin (connecté) : envoyer le lien par e-mail, lister les liens d'une consultation, en révoquer un.
Côté patient (public, sans compte) : la page `/document/<jeton>` (la même pour tous les jetons : elle ne révèle rien),
son état (`GET /api/public/document/<jeton>` : nom du médecin, langue, essais restants ; jamais le nom du patient) et
l'ouverture du PDF contre le ת״ז (`POST`), limitée par adresse IP en plus des 5 essais par lien."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, liens, rappels
from app.config import get_settings
from app.database import en_utc, get_db
from app.i18n import ErreurApi, t
from app.models import Doctor, LienDocument
from app.pdf import render_pdf
from app.routers.consultations import _get_consultation
from app.security import RateLimiter, current_doctor

router = APIRouter(tags=["liens"])
PAGE = Path(__file__).resolve().parent.parent / "static" / "document.html"
# Par adresse IP, tous liens confondus : un patient tape son numéro 1 à 3 fois ; au-delà, c'est quelqu'un qui essaie.
public_limiter = RateLimiter(20, 15 * 60, nom="lien_document")
etat_limiter = RateLimiter(60, 15 * 60, nom="lien_document_etat")
SANS_CACHE = {"Cache-Control": "no-store"}
FERMES = {"expire": "serveur.lien_expire", "bloque": "serveur.lien_bloque", "revoque": "serveur.lien_revoque"}


class EnvoiDocumentIn(BaseModel):
    kind: Literal["cr", "ordonnance"] = "cr"


class OuvrirIn(BaseModel):
    numero_identite: str = Field(max_length=30)


class LienOut(BaseModel):
    id: int
    genre: str
    created_at: datetime
    expire_le: datetime
    etat: str
    ouvertures: int
    essais_rates: int
    derniere_ouverture: datetime | None
    envoi: str | None  # état de l'e-mail qui l'a porté


class EnvoiDocumentOut(BaseModel):
    lien: LienOut
    envoi: str


def _sortie(lien: LienDocument) -> LienOut:
    return LienOut(id=lien.id, genre=lien.genre, created_at=en_utc(lien.created_at),
                   expire_le=en_utc(lien.expire_le), etat=liens.etat(lien), ouvertures=lien.ouvertures,
                   essais_rates=lien.essais_rates, derniere_ouverture=en_utc(lien.derniere_ouverture),
                   envoi=lien.courriel.envoi if lien.courriel is not None else None)


# ---------- Médecin ----------

@router.post("/api/consultations/{cid}/envoi-courriel", status_code=201, response_model=EnvoiDocumentOut)
def envoyer_document(cid: int, body: EnvoiDocumentIn, db: Session = Depends(get_db),
                     doctor: Doctor = Depends(current_doctor)):
    lien, courriel = liens.creer_et_envoyer(db, doctor, _get_consultation(db, doctor, cid), body.kind)
    db.commit()
    db.refresh(lien)
    return EnvoiDocumentOut(lien=_sortie(lien), envoi=courriel.envoi)


@router.get("/api/consultations/{cid}/envoi-possible")
def envoi_possible(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """19.3 : l'écran grise « Envoyer au patient » et dit pourquoi, avant le clic (même règle que l'envoi)."""
    refus = liens.obstacle(db, doctor, _get_consultation(db, doctor, cid))
    return {"possible": refus is None, "code": refus.code if refus else None, "raison": refus.detail if refus else None}


@router.get("/api/consultations/{cid}/liens", response_model=list[LienOut])
def liens_de_la_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _get_consultation(db, doctor, cid)
    return [_sortie(lien) for lien in db.scalars(select(LienDocument).where(
        LienDocument.consultation_id == c.id, LienDocument.doctor_id == doctor.id).order_by(LienDocument.id.desc()))]


@router.post("/api/liens/{lid}/revoquer", response_model=LienOut)
def revoquer(lid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    lien = db.get(LienDocument, lid)
    if lien is None or lien.doctor_id != doctor.id or lien.patient.archived_at is not None:
        raise ErreurApi(404, "serveur.lien_introuvable")
    if lien.revoque_le is None:
        lien.revoque_le = datetime.now(UTC)
        audit.log(db, doctor.id, "lien_revoque", "lien", lien.id)
        db.commit()
    return _sortie(lien)


# ---------- Patient (public) ----------

@router.get("/document/{jeton}", include_in_schema=False)
def page(jeton: str):
    """La page ne dépend pas du jeton : elle le lit dans l'adresse et demande l'état à l'API."""
    return FileResponse(PAGE, media_type="text/html", headers=SANS_CACHE)


def _lien_ou_404(db: Session, jeton: str, verrou: bool = False) -> LienDocument:
    lien = liens.trouver(db, jeton, verrou)
    if lien is None:
        raise ErreurApi(404, "serveur.lien_introuvable")
    return lien


def _etat_public(db: Session, lien: LienDocument) -> dict:
    doctor = db.get(Doctor, lien.doctor_id)
    langue = rappels.langue_du_patient(lien.patient, doctor)
    return {"etat": liens.etat(lien), "langue": langue, "medecin": t("medecin.titre", langue, nom=doctor.full_name),
            "essais_restants": max(0, get_settings().lien_document_essais - lien.essais_rates),
            "expire_le": en_utc(lien.expire_le)}


@router.get("/api/public/document/{jeton}", include_in_schema=False, dependencies=[Depends(etat_limiter)])
def etat_public(jeton: str, db: Session = Depends(get_db)):
    return _etat_public(db, _lien_ou_404(db, jeton))


def _refus(statut: int, cle: str, etat: dict) -> JSONResponse:
    return JSONResponse(jsonable_encoder({"detail": t(cle, etat["langue"]), "code": cle, **etat}), status_code=statut,
                        headers=SANS_CACHE, media_type="application/json")


@router.post("/api/public/document/{jeton}", include_in_schema=False, dependencies=[Depends(public_limiter)])
def ouvrir(jeton: str, body: OuvrirIn, db: Session = Depends(get_db)):
    """Bon ת״ז : le PDF, en téléchargement, jamais gardé en cache. Faux : un essai de moins (403), puis bloqué (410)."""
    lien = _lien_ou_404(db, jeton, verrou=True)
    etat = _etat_public(db, lien)
    if etat["etat"] != "valide":
        return _refus(410, FERMES[etat["etat"]], etat)
    maintenant = datetime.now(UTC)
    if not liens.bon_numero(lien, body.numero_identite):
        lien.essais_rates += 1
        audit.log(db, lien.doctor_id, "lien_echec", "lien", lien.id)
        if lien.essais_rates >= get_settings().lien_document_essais:
            lien.bloque_le = maintenant
            audit.log(db, lien.doctor_id, "lien_bloque", "lien", lien.id)
        db.commit()
        etat = _etat_public(db, lien)
        if etat["etat"] == "bloque":
            return _refus(410, "serveur.lien_bloque", etat)
        return _refus(403, "serveur.lien_mauvais_numero", etat)
    lien.ouvertures += 1
    lien.derniere_ouverture = maintenant
    audit.log(db, lien.doctor_id, "lien_ouvert", "lien", lien.id)
    db.commit()
    doctor = db.get(Doctor, lien.doctor_id)
    pdf = render_pdf(lien.genre, doctor, lien.patient, lien.consultation)
    nom = "ordonnance.pdf" if lien.genre == "ordonnance" else "compte-rendu.pdf"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"', **SANS_CACHE})
