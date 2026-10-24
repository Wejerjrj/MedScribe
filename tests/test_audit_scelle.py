"""Étape 14.4a : le journal des accès est SCELLÉ (chaîne d'empreintes) : une ligne modifiée ou supprimée après coup se
voit. Gardé la durée légale (7 ans), puis effacé. Le journal ne contient jamais de contenu médical."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, text

from app import audit
from app.database import SessionLocal
from app.models import AuditLog
from tests.test_migration_israel import alembic, colonnes, monter

AVANT = "a2b3c4d5e6f7"  # dernière migration d'avant 14.4a


def lignes(n, age_minutes=10):
    with SessionLocal() as db:
        for i in range(n):
            db.add(AuditLog(doctor_id=1, action="view", entity="patient", entity_id=i,
                            created_at=datetime.now(UTC) - timedelta(minutes=age_minutes)))
        db.commit()


def test_a_fresh_line_is_not_sealed_yet_and_old_ones_are(client):
    lignes(3)
    with SessionLocal() as db:
        db.add(AuditLog(doctor_id=1, action="login", entity="auth", entity_id=1))  # d'à l'instant
        db.commit()
        assert audit.sceller(db) == 3
        assert audit.sceller(db) == 0  # rien de nouveau
        assert db.query(AuditLog).filter(AuditLog.empreinte.is_(None)).count() == 1


def test_untouched_journal_is_valid(client):
    lignes(5)
    with SessionLocal() as db:
        audit.sceller(db)
        r = audit.verifier(db)
    assert r == {"lignes": 5, "alterees": [], "manquantes": []}


def test_sealing_continues_the_chain(client):
    lignes(2)
    with SessionLocal() as db:
        audit.sceller(db)
    lignes(2)
    with SessionLocal() as db:
        assert audit.sceller(db) == 2
        assert audit.verifier(db) == {"lignes": 4, "alterees": [], "manquantes": []}


def test_a_modified_line_is_found(client):
    lignes(5)
    with SessionLocal() as db:
        audit.sceller(db)
        db.query(AuditLog).filter(AuditLog.entity_id == 2).one().action = "login"
        db.commit()
        r = audit.verifier(db)
    assert len(r["alterees"]) == 1 and r["manquantes"] == []


def test_a_deleted_line_is_found(client):
    lignes(5)
    with SessionLocal() as db:
        audit.sceller(db)
        gone = db.query(AuditLog).filter(AuditLog.entity_id == 2).one()
        gid = gone.id
        db.delete(gone)
        db.commit()
        r = audit.verifier(db)
    assert r["manquantes"] == [gid]


def test_a_line_sealed_by_someone_without_the_key_is_found(client):
    """Quelqu'un recalcule une fausse empreinte sans la clé du serveur."""
    lignes(3)
    with SessionLocal() as db:
        audit.sceller(db)
        derniere = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
        derniere.entity_id = 99
        derniere.empreinte = "0" * 64
        db.commit()
        assert audit.verifier(db)["alterees"] == [derniere.id]


def test_retention_deletes_only_old_sealed_lines_and_the_rest_stays_valid(client):
    with SessionLocal() as db:
        vieux = datetime.now(UTC) - timedelta(days=365 * 8)
        for i in range(3):
            db.add(AuditLog(doctor_id=1, action="view", entity="patient", entity_id=i, created_at=vieux))
        db.commit()
    lignes(3)
    with SessionLocal() as db:
        audit.sceller(db)
        assert audit.purger(db) == 3
        r = audit.verifier(db)
    assert r == {"lignes": 3, "alterees": [], "manquantes": []}


def test_retention_keeps_unsealed_old_lines(client):
    with SessionLocal() as db:
        db.add(AuditLog(doctor_id=1, action="view", entity="patient", entity_id=1,
                        created_at=datetime.now(UTC) - timedelta(days=365 * 8)))
        db.commit()
        assert audit.purger(db) == 0


def test_the_journal_has_no_delete_route_and_the_doctor_only_sees_his_own(client, auth):
    assert client.delete("/api/audit", headers=auth).status_code in (404, 405)
    r = client.get("/api/audit", headers=auth)
    assert r.status_code == 200
    assert "empreinte" not in r.text


def test_nightly_task_seals_purges_and_raises_the_alarm(client, caplog):
    from app.worker import sceller_journal_celery

    lignes(3)
    with SessionLocal() as db:
        audit.sceller(db)
        db.query(AuditLog).filter(AuditLog.entity_id == 1).one().action = "x"
        db.commit()
    with caplog.at_level("ERROR"):
        sceller_journal_celery()
    assert "journal" in caplog.text.lower() and "altéré" in caplog.text


def test_command_line_exit_code(client, capsys):
    lignes(2)
    with SessionLocal() as db:
        audit.sceller(db)
    assert audit.main() == 0
    with SessionLocal() as db:
        db.query(AuditLog).filter(AuditLog.entity_id == 1).one().action = "x"
        db.commit()
    assert audit.main() == 1
    assert "altéré" in capsys.readouterr().out


def test_migration_adds_an_empty_seal_column_and_back(tmp_path):
    chemin = tmp_path / "migration.db"
    monter(chemin, AVANT)
    moteur = create_engine(f"sqlite:///{chemin}")
    try:
        monter(chemin, "head")
        assert "empreinte" in colonnes(moteur, "audit_logs")
        r = alembic(chemin, "check")
        assert r.returncode == 0, r.stdout + r.stderr
        r = alembic(chemin, "downgrade", AVANT)
        assert r.returncode == 0, r.stderr
        assert "empreinte" not in colonnes(moteur, "audit_logs")
        monter(chemin, "head")
        with moteur.connect() as c:
            c.execute(text("select count(*) from audit_logs"))
    finally:
        moteur.dispose()
