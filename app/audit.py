"""Access log (who did what, when; never any medical content).

Step 14.4a: the log is SEALED. Each line gets an HMAC fingerprint that depends on its content AND on the fingerprint of the
previous line (a chain): changing a line, replacing it with a fake one, or deleting one in the middle shows up (`verifier`).
The seal is applied every hour by the worker to lines older than 2 minutes (the time for transactions in progress to finish).
Accepted limits: a line can still be changed during that hour; whoever knows `SECRET_KEY` can recompute the chain (the host
also takes away from the application the right to change or erase the log in the database, see 14.5); deleting the LAST lines
does not show until the next seal.
Retention: `AUDIT_CONSERVATION_ANS` (7 years), then sealed lines older than that are erased."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import en_utc, pour_requete
from app.models import AuditLog

DELAI_SCEAU = timedelta(minutes=2)


def log(db: Session, doctor_id: int | None, action: str, entity: str, entity_id: int | None = None) -> None:
    """Adds an audit line (the caller commits)."""
    db.add(AuditLog(doctor_id=doctor_id, action=action, entity=entity, entity_id=entity_id))


def _cle() -> bytes:
    return hashlib.sha256(b"journal-audit|" + get_settings().secret_key.encode()).digest()


def _empreinte(precedente: str, ligne: AuditLog) -> str:
    quand = en_utc(ligne.created_at)
    contenu = "|".join([precedente, str(ligne.id), str(ligne.doctor_id), ligne.action, ligne.entity,
                        str(ligne.entity_id), quand.astimezone(UTC).isoformat(timespec="seconds")])
    return hmac.new(_cle(), contenu.encode(), hashlib.sha256).hexdigest()


def sceller(db: Session) -> int:
    """Seals, in order, the not yet sealed lines older than 2 minutes. Returns how many."""
    derniere = db.scalars(select(AuditLog).where(AuditLog.empreinte.is_not(None))
                          .order_by(AuditLog.id.desc()).limit(1)).first()
    precedente = derniere.empreinte if derniere else ""
    q = select(AuditLog).where(AuditLog.empreinte.is_(None),
                               AuditLog.created_at < pour_requete(db, datetime.now(UTC) - DELAI_SCEAU))
    if derniere:
        q = q.where(AuditLog.id > derniere.id)
    n = 0
    for ligne in db.scalars(q.order_by(AuditLog.id)).all():
        precedente = ligne.empreinte = _empreinte(precedente, ligne)
        n += 1
    db.commit()
    return n


def verifier(db: Session) -> dict:
    """Reads the chain back. `alterees` = lines whose content no longer matches the fingerprint, `manquantes` = numbers
    missing between two sealed lines. The first line kept is the starting point (older ones may have been erased when
    they expired)."""
    alterees, manquantes, n = [], [], 0
    precedente, avant_id = None, None
    for ligne in db.scalars(select(AuditLog).where(AuditLog.empreinte.is_not(None)).order_by(AuditLog.id)):
        n += 1
        if precedente is not None:
            manquantes.extend(range(avant_id + 1, ligne.id))
            if ligne.empreinte != _empreinte(precedente, ligne):
                alterees.append(ligne.id)
        precedente, avant_id = ligne.empreinte, ligne.id  # the chain restarts from the written fingerprint
    return {"lignes": n, "alterees": alterees, "manquantes": manquantes}


def purger(db: Session) -> int:
    """Erases the SEALED lines older than the retention period (the others stay). Returns how many."""
    limite = datetime.now(UTC) - timedelta(days=365 * get_settings().audit_conservation_ans)
    n = db.query(AuditLog).filter(AuditLog.empreinte.is_not(None), AuditLog.created_at < pour_requete(db, limite)).delete()
    db.commit()
    return n


def main() -> int:
    """`python -m app.audit`: checks the log. Exit code 1 if a line is altered or missing."""
    from app.database import SessionLocal

    with SessionLocal() as db:
        r = verifier(db)
    if r["alterees"] or r["manquantes"]:
        print(f"Journal altéré : lignes modifiées {r['alterees']}, lignes manquantes {r['manquantes']}")
        return 1
    print(f"Journal intact ({r['lignes']} lignes scellées).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
