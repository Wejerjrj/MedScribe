"""Journal des accès (qui a fait quoi, quand ; jamais de contenu médical).

Étape 14.4a : le journal est SCELLÉ. Chaque ligne reçoit une empreinte HMAC qui dépend de son contenu ET de l'empreinte
de la ligne précédente (chaîne) : modifier une ligne, la faire remplacer par une fausse, ou en supprimer une au milieu
se voit (`verifier`). Le scellé est posé toutes les heures par le worker sur les lignes de plus de 2 minutes (le temps
que les transactions en cours se terminent). Limites assumées : une ligne se modifie encore pendant cette heure ; qui
connaît `SECRET_KEY` peut recalculer la chaîne (l'hébergeur retire aussi à l'application le droit de modifier ou
d'effacer le journal en base, voir 14.5) ; supprimer les DERNIÈRES lignes ne se voit pas avant le scellé suivant.
Conservation : `AUDIT_CONSERVATION_ANS` (7 ans), puis effacement des lignes scellées plus anciennes."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLog

DELAI_SCEAU = timedelta(minutes=2)


def log(db: Session, doctor_id: int | None, action: str, entity: str, entity_id: int | None = None) -> None:
    """Ajoute une ligne d'audit (le commit est fait par l'appelant)."""
    db.add(AuditLog(doctor_id=doctor_id, action=action, entity=entity, entity_id=entity_id))


def _cle() -> bytes:
    return hashlib.sha256(b"journal-audit|" + get_settings().secret_key.encode()).digest()


def _empreinte(precedente: str, ligne: AuditLog) -> str:
    quand = ligne.created_at
    if quand.tzinfo is None:  # SQLite rend des dates sans fuseau (toujours UTC chez nous)
        quand = quand.replace(tzinfo=UTC)
    contenu = "|".join([precedente, str(ligne.id), str(ligne.doctor_id), ligne.action, ligne.entity,
                        str(ligne.entity_id), quand.astimezone(UTC).isoformat(timespec="seconds")])
    return hmac.new(_cle(), contenu.encode(), hashlib.sha256).hexdigest()


def _date(db: Session, quand: datetime) -> datetime:
    """SQLite compare des dates sans fuseau."""
    return quand.replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else quand


def sceller(db: Session) -> int:
    """Scelle, dans l'ordre, les lignes pas encore scellées de plus de 2 minutes. Renvoie leur nombre."""
    derniere = db.scalars(select(AuditLog).where(AuditLog.empreinte.is_not(None))
                          .order_by(AuditLog.id.desc()).limit(1)).first()
    precedente = derniere.empreinte if derniere else ""
    q = select(AuditLog).where(AuditLog.empreinte.is_(None),
                               AuditLog.created_at < _date(db, datetime.now(UTC) - DELAI_SCEAU))
    if derniere:
        q = q.where(AuditLog.id > derniere.id)
    n = 0
    for ligne in db.scalars(q.order_by(AuditLog.id)).all():
        precedente = ligne.empreinte = _empreinte(precedente, ligne)
        n += 1
    db.commit()
    return n


def verifier(db: Session) -> dict:
    """Relit la chaîne. `alterees` = lignes dont le contenu ne correspond plus à l'empreinte, `manquantes` = numéros
    absents entre deux lignes scellées. La première ligne gardée sert de point de départ (les plus anciennes ont pu
    être effacées à l'échéance)."""
    alterees, manquantes, n = [], [], 0
    precedente, avant_id = None, None
    for ligne in db.scalars(select(AuditLog).where(AuditLog.empreinte.is_not(None)).order_by(AuditLog.id)):
        n += 1
        if precedente is not None:
            manquantes.extend(range(avant_id + 1, ligne.id))
            if ligne.empreinte != _empreinte(precedente, ligne):
                alterees.append(ligne.id)
        precedente, avant_id = ligne.empreinte, ligne.id  # la chaîne repart de l'empreinte écrite
    return {"lignes": n, "alterees": alterees, "manquantes": manquantes}


def purger(db: Session) -> int:
    """Efface les lignes SCELLÉES plus vieilles que la durée de conservation (les autres restent). Renvoie leur nombre."""
    limite = datetime.now(UTC) - timedelta(days=365 * get_settings().audit_conservation_ans)
    n = db.query(AuditLog).filter(AuditLog.empreinte.is_not(None), AuditLog.created_at < _date(db, limite)).delete()
    db.commit()
    return n


def main() -> int:
    """`python -m app.audit` : vérifie le journal. Code de sortie 1 si une ligne est altérée ou manque."""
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
