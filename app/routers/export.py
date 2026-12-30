"""Export of the whole practice as a ZIP (step 16.2a): the doctor keeps a copy or leaves with their data.

Step 19.7: built in the background by the worker (`cabinet_export`); the screen follows the progress then downloads the
ZIP, decrypted on the fly, for `EXPORT_HEURES` hours."""

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, cabinet_export
from app.crypto import morceaux_dechiffres
from app.database import en_utc, get_db
from app.i18n import ErreurApi
from app.models import Doctor, ExportCabinet
from app.schemas import ExportOut
from app.security import current_doctor
from app.worker import export_cabinet_celery

router = APIRouter(prefix="/api/export", tags=["export"])


def _sortie(e: ExportCabinet) -> ExportOut:
    return ExportOut(id=e.id, statut=e.statut, fait=e.fait, total=e.total, created_at=en_utc(e.created_at),
                     expire_le=cabinet_export.expire_le(e) if e.statut == "pret" else None)


def _export_ou_404(db: Session, doctor: Doctor, eid: int) -> ExportCabinet:
    e = db.get(ExportCabinet, eid)
    if e is None or e.doctor_id != doctor.id:
        raise ErreurApi(404, "serveur.export_introuvable")
    if cabinet_export.expirer_si_bloque(e):  # the screen then stops waiting
        db.commit()
    return e


@router.post("/cabinet", status_code=202, response_model=ExportOut)
def lancer_export(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """The whole practice of the logged-in doctor (active and archived patients), built by the worker; logged, without
    data in the log. An export already in progress is returned as it is (never two at a time)."""
    e, nouveau = cabinet_export.lancer(db, doctor)
    db.commit()
    if nouveau:
        export_cabinet_celery.delay(e.id)
        db.refresh(e)
    return _sortie(e)


@router.get("/cabinet", response_model=ExportOut | None)
def dernier_export(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """The doctor's last export (reopened Settings find an export ready or in progress), or null."""
    e = db.scalars(select(ExportCabinet).where(ExportCabinet.doctor_id == doctor.id)
                   .order_by(ExportCabinet.id.desc())).first()
    if e is not None and cabinet_export.expirer_si_bloque(e):
        db.commit()
    return _sortie(e) if e else None


@router.get("/cabinet/{eid}", response_model=ExportOut)
def suivre_export(eid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    return _sortie(_export_ou_404(db, doctor, eid))


@router.get("/cabinet/{eid}/zip")
def telecharger_export(eid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """The ZIP, decrypted chunk by chunk (never all in memory); 410 once expired, 409 not ready yet."""
    e = _export_ou_404(db, doctor, eid)
    if e.statut in ("en_cours", "erreur"):
        raise ErreurApi(409, "serveur.export_pas_pret" if e.statut == "en_cours" else "serveur.export_erreur")
    chemin = cabinet_export.chemin_pret(e)
    if chemin is None:
        raise ErreurApi(410, "serveur.export_expire")
    audit.log(db, doctor.id, "export_cabinet_telecharge", "cabinet", doctor.id)
    db.commit()
    nom = f"medscribe_cabinet_{en_utc(e.fini_le).date().isoformat()}.zip"
    return StreamingResponse(morceaux_dechiffres(chemin), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{nom}"',
                                      "Cache-Control": "no-store"})
