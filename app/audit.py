from sqlalchemy.orm import Session

from app.models import AuditLog


def log(db: Session, doctor_id: int | None, action: str, entity: str, entity_id: int | None = None) -> None:
    """Ajoute une ligne d'audit (le commit est fait par l'appelant)."""
    db.add(AuditLog(doctor_id=doctor_id, action=action, entity=entity, entity_id=entity_id))
