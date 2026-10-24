"""Étape 14.4c : sauvegardes chiffrées de la base ET restauration vérifiée. Une sauvegarde sans restauration testée
n'est pas une sauvegarde : chaque nuit, la copie est aussitôt rouverte dans une base temporaire et relue."""

import sqlite3
import subprocess

import pytest

from app import crypto, sauvegarde
from app.config import get_settings


def test_backup_is_encrypted_and_restorable(client, auth, patient, tmp_path):
    f = sauvegarde.sauvegarder(tmp_path)
    brut = f.read_bytes()
    assert b"SQLite format" not in brut and b"Dupont" not in brut and b"039337423" not in brut
    cible = tmp_path / "restauree.db"
    sauvegarde.restaurer(f, cible)
    con = sqlite3.connect(cible)
    try:
        assert con.execute("select count(*) from patients").fetchone()[0] == 1
        assert con.execute("select nom from patients").fetchone()[0] == "Dupont"
    finally:
        con.close()


def test_check_reopens_the_copy_and_reads_encrypted_data(client, auth, patient, tmp_path):
    f = sauvegarde.sauvegarder(tmp_path)
    r = sauvegarde.controler(f)
    assert r["medecins"] == 1 and r["patients"] == 1


def test_check_fails_on_a_modified_or_cut_copy(client, auth, patient, tmp_path):
    f = sauvegarde.sauvegarder(tmp_path)
    brut = bytearray(f.read_bytes())
    brut[len(brut) // 2] ^= 1
    f.write_bytes(bytes(brut))
    with pytest.raises(crypto.FichierIllisible):
        sauvegarde.controler(f)
    g = sauvegarde.sauvegarder(tmp_path)
    g.write_bytes(g.read_bytes()[:-50])
    with pytest.raises(crypto.FichierIllisible):
        sauvegarde.controler(g)


def test_restore_never_overwrites_a_database(client, auth, tmp_path):
    f = sauvegarde.sauvegarder(tmp_path)
    cible = tmp_path / "existante.db"
    cible.write_bytes(b"x")
    with pytest.raises(FileExistsError):
        sauvegarde.restaurer(f, cible)
    assert cible.read_bytes() == b"x"


def test_only_the_newest_copies_are_kept(client, auth, tmp_path):
    for i in range(5):
        (tmp_path / f"medscribe-2026010{i}-000000.sauvegarde").write_bytes(b"x")
    (tmp_path / "autre.txt").write_bytes(b"x")
    sauvegarde.sauvegarder(tmp_path, conserver=3)
    noms = sorted(p.name for p in tmp_path.glob("medscribe-*.sauvegarde"))
    assert len(noms) == 3 and "medscribe-20260100-000000.sauvegarde" not in noms
    assert (tmp_path / "autre.txt").exists()


def test_nightly_task(client, auth, patient, tmp_path, monkeypatch, caplog):
    from app.worker import sauvegarde_nocturne_celery

    assert sauvegarde_nocturne_celery() is False  # BACKUP_DIR vide : rien à faire
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        assert sauvegarde_nocturne_celery() is True
        assert len(list(tmp_path.glob("medscribe-*.sauvegarde"))) == 1
        monkeypatch.setattr(sauvegarde, "controler", lambda f: (_ for _ in ()).throw(RuntimeError("illisible")))
        with caplog.at_level("ERROR"):
            assert sauvegarde_nocturne_celery() is False
        assert "sauvegarde" in caplog.text.lower()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_postgres_uses_pg_dump_and_pg_restore(tmp_path, monkeypatch):
    """Pas de PostgreSQL ici : on vérifie les commandes, sans mot de passe dans les arguments."""
    from sqlalchemy.engine import make_url

    appels = []

    def faux(cmd, **kw):
        appels.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, stdout=b"DUMP", stderr=b"")

    monkeypatch.setattr(subprocess, "run", faux)
    url = make_url("postgresql+psycopg://medecin:secret@db:5432/medscribe")
    f = sauvegarde.sauvegarder(tmp_path, url=url)
    cmd, kw = appels[0]
    assert cmd[0] == "pg_dump" and "-Fc" in cmd and "secret" not in " ".join(cmd)
    assert kw["env"]["PGPASSWORD"] == "secret"
    assert crypto.lire_chiffre(f) == b"DUMP"
    sauvegarde.restaurer(f, "postgresql+psycopg://medecin:secret@db:5432/neuve", url=url)
    cmd, kw = appels[1]
    assert cmd[0] == "pg_restore" and "secret" not in " ".join(cmd) and kw["input"] == b"DUMP"
