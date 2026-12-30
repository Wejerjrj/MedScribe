"""Step 13.5d: migration of the database to the Israel-only product. The accounts from before 12.8 still in France move to
Israel (Israel time); the columns `doctors.pays`, `doctors.rpps`, `doctors.numero_am` and `patients.numero_secu` (NIR) are
removed — nothing read them any more since 13.5b / 13.5c, and no real data exists (no real patient before the end of phase
14). The downgrade recreates them empty.

Alembic runs in a separate process, on a throwaway database: its `env.py` reads `DATABASE_URL` and its logging
configuration (`alembic.ini`) must not touch the tests' logging."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

RACINE = Path(__file__).parent.parent
AVANT = "e9f0a1b2c3d4"  # last migration before 13.5d


def alembic(base: Path, *arguments: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{base}", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, "-m", "alembic", *arguments], cwd=RACINE, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=300, check=False)  # the test reads the code


def monter(base: Path, cible: str) -> None:
    r = alembic(base, "upgrade", cible)
    assert r.returncode == 0, r.stderr


def colonnes(moteur, table: str) -> set[str]:
    return {c["name"] for c in inspect(moteur).get_columns(table)}


@pytest.fixture
def base(tmp_path):
    """Database at the migration before 13.5d: an old Paris account (RPPS, health insurance no., 5-digit postcode), an
    Israeli account, a patient with a NIR (encrypted in the real database; here any text)."""
    chemin = tmp_path / "migration.db"
    monter(chemin, AVANT)
    moteur = create_engine(f"sqlite:///{chemin}")
    with moteur.begin() as conn:
        conn.execute(text(
            "INSERT INTO doctors (id, email, password_hash, full_name, specialty, rpps, numero_am, code_postal, ville,"
            " pays, fuseau, created_at) VALUES (1, 'paris@example.com', '-', 'Dr Paris', 'MG', '10101010101',"
            " '751234567', '75011', 'Paris', 'FR', 'Europe/Paris', '2026-10-01 08:00:00')"))
        conn.execute(text(
            "INSERT INTO doctors (id, email, password_hash, full_name, specialty, code_postal, ville, pays, fuseau,"
            " created_at) VALUES (2, 'tlv@example.com', '-', 'Dr Barak', 'MG', '6688101', 'Tel-Aviv', 'IL',"
            " 'Asia/Jerusalem', '2026-10-18 08:00:00')"))
        conn.execute(text(
            "INSERT INTO patients (id, doctor_id, nom, prenom, numero_secu, created_at)"
            " VALUES (1, 1, 'Dupont', 'Jean', 'nir-chiffre', '2026-10-01 08:00:00')"))
    yield chemin, moteur
    moteur.dispose()


def test_upgrade_moves_old_french_accounts_to_israel_and_drops_french_columns(base):
    chemin, moteur = base
    monter(chemin, "head")
    assert not {"pays", "rpps", "numero_am"} & colonnes(moteur, "doctors")
    assert "numero_secu" not in colonnes(moteur, "patients")
    with moteur.connect() as conn:
        medecins = conn.execute(text("SELECT email, fuseau, code_postal, ville FROM doctors ORDER BY id")).all()
        # 5-digit postcode kept: to be fixed at the next profile change (plan of 13.2).
        assert medecins == [("paris@example.com", "Asia/Jerusalem", "75011", "Paris"),
                            ("tlv@example.com", "Asia/Jerusalem", "6688101", "Tel-Aviv")]
        assert conn.execute(text("SELECT nom, prenom FROM patients")).all() == [("Dupont", "Jean")]


def test_a_row_written_without_timezone_is_in_israel(base):
    """Value of the column (and no longer only of the Python model): Israel time."""
    chemin, moteur = base
    monter(chemin, "head")
    with moteur.begin() as conn:
        conn.execute(text("INSERT INTO doctors (email, password_hash, full_name, specialty, created_at)"
                          " VALUES ('neuf@example.com', '-', 'Dr Neuf', 'MG', '2026-10-20 08:00:00')"))
        assert conn.execute(text("SELECT fuseau FROM doctors WHERE email = 'neuf@example.com'")).scalar() \
            == "Asia/Jerusalem"


def test_models_match_the_migrated_database(base):
    """`alembic check`: the models and the migrated database are identical (no column forgotten on either side)."""
    chemin, _ = base
    monter(chemin, "head")
    r = alembic(chemin, "check")
    assert r.returncode == 0, r.stdout + r.stderr


def test_downgrade_brings_back_empty_columns_then_upgrade_again(base):
    """Downgrade: columns recreated EMPTY (nothing is made up), all accounts "IL" (they are in Israel); upgrading again is
    possible afterwards."""
    chemin, moteur = base
    monter(chemin, "head")
    r = alembic(chemin, "downgrade", AVANT)
    assert r.returncode == 0, r.stderr
    assert {"pays", "rpps", "numero_am"} <= colonnes(moteur, "doctors")
    assert "numero_secu" in colonnes(moteur, "patients")
    with moteur.connect() as conn:
        assert conn.execute(text("SELECT pays, fuseau, rpps, numero_am FROM doctors ORDER BY id")).all() == [
            ("IL", "Asia/Jerusalem", None, None), ("IL", "Asia/Jerusalem", None, None)]
        assert conn.execute(text("SELECT numero_secu FROM patients")).scalar() is None
    monter(chemin, "head")
    assert "pays" not in colonnes(moteur, "doctors")
