"""Step 18.5d: a single function for each rule repeated between modules (dates read from the database, a token's
fingerprint).

The tests of each screen prove that the behaviour did not change; these ones prove the rule itself and stop it from being
rewritten by hand elsewhere."""

import re
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from app.database import en_utc, pour_requete
from app.security import empreinte_jeton

APP = Path(__file__).resolve().parent.parent / "app"
ISRAEL_ETE = timezone(timedelta(hours=3))


def _base(dialecte: str):
    return SimpleNamespace(bind=SimpleNamespace(dialect=SimpleNamespace(name=dialecte)))


def test_a_date_read_from_sqlite_is_utc():
    assert en_utc(datetime(2026, 10, 27, 8, 0)) == datetime(2026, 10, 27, 8, 0, tzinfo=UTC)
    deja = datetime(2026, 10, 27, 11, 0, tzinfo=ISRAEL_ETE)
    assert en_utc(deja) is deja  # a date that has its time zone is not touched
    assert en_utc(None) is None


def test_a_date_compared_in_sqlite_is_converted_to_utc_before_losing_its_zone():
    heure_israel = datetime(2026, 10, 27, 11, 0, tzinfo=ISRAEL_ETE)
    assert pour_requete(_base("sqlite"), heure_israel) == datetime(2026, 10, 27, 8, 0)
    assert pour_requete(_base("sqlite"), datetime(2026, 10, 27, 8, 0)) == datetime(2026, 10, 27, 8, 0)  # already UTC
    assert pour_requete(_base("postgresql"), heure_israel) is heure_israel


def test_a_token_is_stored_as_its_sha256():
    assert empreinte_jeton("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_the_rules_are_not_rewritten_by_hand_elsewhere():
    """A module that needs one of these rules calls the shared function."""
    regles = {
        "date sans fuseau lue comme UTC": re.compile(r"else \w[\w.\[\]]*\.replace\(tzinfo=UTC\)"),
        "fuseau ôté pour SQLite": re.compile(r"replace\(tzinfo=None\) if db\.bind"),
        "empreinte d'un jeton seul": re.compile(r"def \w*empreinte\w*\(jeton: str\)"),  # prise_rdv : jeton + code
    }
    fautes = []
    for f in APP.rglob("*.py"):
        if f.name in ("database.py", "security.py"):
            continue
        texte = f.read_text(encoding="utf-8")
        fautes += [f"{f.relative_to(APP)} : {nom}" for nom, motif in regles.items() if motif.search(texte)]
    assert not fautes, fautes


def test_every_module_says_what_it_is():
    """18.5f: the first thing a reader sees of a module is what it does (map: docs/architecture.md)."""
    import ast
    muets = [str(f.relative_to(APP)) for f in APP.rglob("*.py")
             if f.read_text(encoding="utf-8").strip() and not ast.get_docstring(ast.parse(f.read_text(encoding="utf-8")))]
    assert not muets, muets
