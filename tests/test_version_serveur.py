"""Étape 11.1 : un serveur lancé avant une mise à jour du code (uvicorn sans --reload resté ouvert) sert l'interface
à jour (lue sur le disque) avec une API périmée → écrans cassés (« Cannot read properties of undefined (reading
'length') » dans l'historique des consultations : l'API d'avant 7.1 ne renvoyait pas les compléments).
Le serveur dit donc si son code Python a changé sur le disque depuis son lancement, et l'interface le signale."""

import json
import re
from pathlib import Path

from app import main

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
    # L'interface est relue sur le disque à chaque requête, et __pycache__ change sans que le code change.
    (tmp_path / "app.js").write_text("// modifié\n", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"\0")
    assert main.empreinte_code(tmp_path) == depart
    (tmp_path / "routers" / "a.py").write_text("x = 2\n", encoding="utf-8")
    assert main.empreinte_code(tmp_path) != depart
    (tmp_path / "routers" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("", encoding="utf-8")  # fichier ajouté
    assert main.empreinte_code(tmp_path) != depart


def test_unreadable_file_is_not_a_false_alarm(client, monkeypatch):
    """OneDrive verrouille parfois un fichier un instant : pas de faux bandeau « redémarrez le serveur »."""
    def illisible(*_):
        raise OSError(22, "Invalid argument")
    monkeypatch.setattr(main, "empreinte_code", illisible)
    assert client.get("/api/config").json()["code_a_jour"] is True


def test_database_behind_the_migrations_is_reported(tmp_path):
    """Étape 11.3 : la base locale était restée avant la migration des tâches (10.9) → accueil cassé. Une base gérée
    par Alembic qui n'est pas à la dernière migration est signalée."""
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
    """Base des tests (create_all) : pas de table alembic_version, elle a déjà toutes les tables."""
    assert client.get("/api/config").json()["base_a_jour"] is True


def bandeau() -> str:
    """Le bandeau d'alertes (fonction redessinée dans la langue de l'interface depuis l'étape 11.7)."""
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    debut = source.index("function afficherBandeau(")
    return source[debut:source.index("\n}\n", debut)]


def test_interface_warns_when_the_database_is_outdated():
    assert 'config.base_a_jour === false) alertes.push(tr("bandeau.base"))' in bandeau()
    for code in ("fr", "en", "he"):  # la commande reste écrite telle quelle, quelle que soit la langue
        textes = json.loads((STATIC / "langues" / f"{code}.json").read_text(encoding="utf-8"))
        assert "alembic upgrade head" in textes["bandeau.base"], code


def test_interface_warns_when_the_server_is_outdated():
    """Un serveur trop ancien ne connaît pas `code_a_jour` : l'absence de confirmation déclenche aussi l'alerte."""
    assert 'config.code_a_jour !== true) alertes.push(tr("bandeau.ancien_code"))' in bandeau()


def test_consultation_screen_survives_missing_lists():
    """Une réponse incomplète ne doit jamais faire planter l'écran de consultation (bug de l'historique)."""
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    debut = source.index("async function viewConsultation(")
    corps = source[debut:source.index("\n}\n", debut)]
    assert "normaliserConsultation(" in corps
    debut = source.index("function normaliserConsultation(")
    regle = source[debut:source.index("\n}\n", debut)]
    for liste in ("complements", "warnings", "symptomes", "medicaments", "examens_a_realiser"):
        assert re.search(rf"\b{liste}\b", regle), liste
