"""Step 11.1: a server started before a code update (uvicorn without --reload left open) serves the up-to-date interface
(read from disk) with an outdated API → broken screens ("Cannot read properties of undefined (reading 'length')" in the
consultation history: the API from before 7.1 did not return the additions).
So the server says whether its Python code has changed on disk since it started, and the interface flags it."""

import json
import re
from pathlib import Path

from app import main
from tests.interface import source_js

STATIC = Path(__file__).parent.parent / "app" / "static"


def test_config_says_the_code_is_up_to_date(client):
    assert client.get("/api/config").json()["code_a_jour"] is True


def test_config_warns_when_the_code_changed_since_startup(client, monkeypatch):
    monkeypatch.setattr(main, "EMPREINTE_AU_DEMARRAGE", "code d'une version précédente")
    assert client.get("/api/config").json()["code_a_jour"] is False


def test_fingerprint_follows_python_code_only(tmp_path):
    (tmp_path / "routers").mkdir()
    (tmp_path / "routers" / "a.py").write_text("x = 1\n", encoding="utf-8")
    depart = main.empreinte_code(tmp_path)
    assert main.empreinte_code(tmp_path) == depart  # stable
    # The interface is read again from disk at each request, and __pycache__ changes without the code changing.
    (tmp_path / "app.js").write_text("// modifié\n", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"\0")
    assert main.empreinte_code(tmp_path) == depart
    (tmp_path / "routers" / "a.py").write_text("x = 2\n", encoding="utf-8")
    assert main.empreinte_code(tmp_path) != depart
    (tmp_path / "routers" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("", encoding="utf-8")  # file added
    assert main.empreinte_code(tmp_path) != depart


def test_unreadable_file_is_not_a_false_alarm(client, monkeypatch):
    """OneDrive sometimes locks a file for a moment: no false "restart the server" banner."""
    def illisible(*_):
        raise OSError(22, "Invalid argument")
    monkeypatch.setattr(main, "empreinte_code", illisible)
    assert client.get("/api/config").json()["code_a_jour"] is True


def test_database_behind_the_migrations_is_reported(tmp_path):
    """Step 11.3: the local database had stayed before the tasks migration (10.9) → broken home screen. A database managed
    by Alembic that is not at the latest migration is flagged."""
    from sqlalchemy import create_engine, text

    moteur = create_engine(f"sqlite:///{tmp_path / 'base.db'}")
    with moteur.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version VALUES ('d0e1f2a3b4c5')"))
    assert main.base_a_jour(moteur) is False
    with moteur.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": main.derniere_migration()})
    assert main.base_a_jour(moteur) is True
    moteur.dispose()


def test_database_created_without_alembic_is_not_a_false_alarm(client):
    """Tests' database (create_all): no alembic_version table, it already has all the tables."""
    assert client.get("/api/config").json()["base_a_jour"] is True


def bandeau() -> str:
    """The warnings banner (function redrawn in the interface's language since step 11.7)."""
    source = source_js()
    debut = source.index("function afficherBandeau(")
    return source[debut:source.index("\n}\n", debut)]


def test_interface_warns_when_the_database_is_outdated():
    assert 'config.base_a_jour === false) alertes.push(tr("bandeau.base"))' in bandeau()
    for code in ("fr", "en", "he"):  # the command stays written as is, whatever the language
        textes = json.loads((STATIC / "langues" / f"{code}.json").read_text(encoding="utf-8"))
        assert "alembic upgrade head" in textes["bandeau.base"], code


def test_interface_warns_when_the_server_is_outdated():
    """A server that is too old does not know `code_a_jour`: a missing confirmation also triggers the warning."""
    assert 'config.code_a_jour !== true) alertes.push(tr("bandeau.ancien_code"))' in bandeau()


def test_consultation_screen_survives_missing_lists():
    """An incomplete answer must never crash the consultation screen (the history bug)."""
    source = source_js()
    debut = source.index("async function viewConsultation(")
    corps = source[debut:source.index("\n}\n", debut)]
    assert "normaliserConsultation(" in corps
    debut = source.index("function normaliserConsultation(")
    regle = source[debut:source.index("\n}\n", debut)]
    for liste in ("complements", "warnings", "symptomes", "medicaments", "examens_a_realiser"):
        assert re.search(rf"\b{liste}\b", regle), liste
