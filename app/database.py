"""Base de données : moteur SQLAlchemy, sessions (`get_db` pour les routes) et les deux règles de dates
(`en_utc`, `pour_requete`)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import overload

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

_url = get_settings().database_url
_args = {"check_same_thread": False} if _url.startswith("sqlite") else {}

# hide_parameters (14.3f) : une erreur SQL n'écrit jamais ses paramètres (nom, valeurs) dans le journal.
engine = create_engine(_url, connect_args=_args, pool_pre_ping=True, hide_parameters=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# ---------- Dates : toutes en UTC dans la base ----------
# SQLite garde les dates sans fuseau (toujours en UTC chez nous), PostgreSQL avec. Ces deux fonctions sont les seules
# à le savoir (18.5d : la même ligne était réécrite dans 16 modules).

@overload
def en_utc(d: datetime) -> datetime: ...
@overload
def en_utc(d: None) -> None: ...
def en_utc(d: datetime | None) -> datetime | None:
    """Date lue dans la base, avec son fuseau : une date sans fuseau (SQLite) est une heure UTC."""
    return d if d is None or d.tzinfo else d.replace(tzinfo=UTC)


def pour_requete(db: Session, d: datetime) -> datetime:
    """Date à comparer dans une requête. SQLite compare des dates sans fuseau : on passe en UTC AVANT d'ôter le
    fuseau (une heure d'Israël comparée telle quelle serait décalée de 2 ou 3 heures)."""
    return en_utc(d).astimezone(UTC).replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else d


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
