"""Database: SQLAlchemy engine, sessions (`get_db` for the routes) and the two date rules (`en_utc`, `pour_requete`)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import overload

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

_url = get_settings().database_url
_args = {"check_same_thread": False} if _url.startswith("sqlite") else {}

# hide_parameters (14.3f): an SQL error never writes its parameters (names, values) to the log.
engine = create_engine(_url, connect_args=_args, pool_pre_ping=True, hide_parameters=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# ---------- Dates: all in UTC in the database ----------
# SQLite keeps dates without a time zone (always UTC here), PostgreSQL with one. These two functions are the only ones that
# know it (18.5d: the same line was rewritten in 16 modules).

@overload
def en_utc(d: datetime) -> datetime: ...
@overload
def en_utc(d: None) -> None: ...
def en_utc(d: datetime | None) -> datetime | None:
    """Date read from the database, with its time zone: a date without a time zone (SQLite) is a UTC time."""
    return d if d is None or d.tzinfo else d.replace(tzinfo=UTC)


def pour_requete(db: Session, d: datetime) -> datetime:
    """Date to compare in a query. SQLite compares dates without a time zone: we move to UTC BEFORE removing the time zone
    (an Israel time compared as it is would be 2 or 3 hours off)."""
    return en_utc(d).astimezone(UTC).replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else d


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
