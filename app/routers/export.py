"""Export du cabinet entier en ZIP (étape 16.2a) : le médecin garde une copie ou part avec ses données."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import audit
from app.cabinet_export import fabriquer_zip
from app.database import get_db
from app.models import Doctor
from app.security import current_doctor

router = APIRouter(prefix="/api/export", tags=["export"])


@router.get("/cabinet")
def exporter_cabinet(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Tout le cabinet du médecin connecté (patients actifs et archivés) ; journalisé, sans donnée dans le journal."""
    audit.log(db, doctor.id, "export_cabinet", "cabinet", doctor.id)
    db.commit()
    fichier = fabriquer_zip(db, doctor)

    def morceaux():
        try:
            while bloc := fichier.read(1024 * 1024):
                yield bloc
        finally:
            fichier.close()  # le fichier temporaire disparaît dès l'envoi

    nom = f"medscribe_cabinet_{datetime.now(UTC).date().isoformat()}.zip"
    return StreamingResponse(morceaux(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{nom}"',
                                      "Cache-Control": "no-store"})
