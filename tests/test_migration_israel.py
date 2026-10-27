"""Étape 13.5d : migration de la base vers le produit israélien seul. Les comptes d'avant 12.8 restés en France
passent en Israël (heure d'Israël) ; les colonnes `doctors.pays`, `doctors.rpps`, `doctors.numero_am` et
`patients.numero_secu` (NIR) sont retirées — plus rien ne les lisait depuis 13.5b / 13.5c, et aucune vraie donnée
n'existe (aucun vrai patient avant la fin de la phase 14). La descente les recrée vides.

Alembic tourne dans un processus à part, sur une base jetable : son `env.py` lit `DATABASE_URL` et sa configuration
des journaux (`alembic.ini`) ne doit pas toucher à ceux des tests."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

RACINE = Path(__file__).parent.parent
AVANT = "e9f0a1b2c3d4"  # dernière migration d'avant 13.5d


def alembic(base: Path, *arguments: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{base}", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, "-m", "alembic", *arguments], cwd=RACINE, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=300, check=False)  # le test lit le code


def monter(base: Path, cible: str) -> None:
    r = alembic(base, "upgrade", cible)
    assert r.returncode == 0, r.stderr


def colonnes(moteur, table: str) -> set[str]:
    return {c["name"] for c in inspect(moteur).get_columns(table)}


@pytest.fixture
def base(tmp_path):
    """Base à la migration d'avant 13.5d : un ancien compte de Paris (RPPS, n° AM, code postal à 5 chiffres), un
    compte israélien, un patient avec un NIR (chiffré dans la vraie base ; ici un texte quelconque)."""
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
        # Code postal à 5 chiffres gardé : à corriger à la prochaine modification du profil (plan de 13.2).
        assert medecins == [("paris@example.com", "Asia/Jerusalem", "75011", "Paris"),
                            ("tlv@example.com", "Asia/Jerusalem", "6688101", "Tel-Aviv")]
        assert conn.execute(text("SELECT nom, prenom FROM patients")).all() == [("Dupont", "Jean")]


def test_a_row_written_without_timezone_is_in_israel(base):
    """Valeur de la colonne (et plus seulement du modèle Python) : heure d'Israël."""
    chemin, moteur = base
    monter(chemin, "head")
    with moteur.begin() as conn:
        conn.execute(text("INSERT INTO doctors (email, password_hash, full_name, specialty, created_at)"
                          " VALUES ('neuf@example.com', '-', 'Dr Neuf', 'MG', '2026-10-20 08:00:00')"))
        assert conn.execute(text("SELECT fuseau FROM doctors WHERE email = 'neuf@example.com'")).scalar() \
            == "Asia/Jerusalem"


def test_models_match_the_migrated_database(base):
    """`alembic check` : les modèles et la base migrée sont identiques (aucune colonne oubliée d'un côté)."""
    chemin, _ = base
    monter(chemin, "head")
    r = alembic(chemin, "check")
    assert r.returncode == 0, r.stdout + r.stderr


def test_downgrade_brings_back_empty_columns_then_upgrade_again(base):
    """Descente : colonnes recréées VIDES (rien n'est inventé), tous les comptes « IL » (ils sont en Israël) ;
    remontée possible ensuite."""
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
