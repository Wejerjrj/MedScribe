"""Étape 14.4b : un audio chiffré resté dans AUDIO_TMP_DIR (worker arrêté en pleine analyse) est effacé au bout de 24 h.
Rien d'autre que les fichiers `.audio` n'est touché ; un fichier récent (analyse en cours) reste."""

import os
import time

from app import retention
from app.config import get_settings


def fichier(dossier, nom, age_h):
    p = dossier / nom
    p.write_bytes(b"chiffre")
    t = time.time() - age_h * 3600
    os.utime(p, (t, t))
    return p


def test_old_orphan_audio_is_erased_recent_and_foreign_files_stay(tmp_path):
    vieux = fichier(tmp_path, "a.audio", 30)
    recent = fichier(tmp_path, "b.audio", 2)
    autre = fichier(tmp_path, "notes.txt", 100)
    assert retention.purger_audio_orphelin(str(tmp_path)) == 1
    assert not vieux.exists() and recent.exists() and autre.exists()


def test_no_directory_or_empty_directory_is_fine(tmp_path):
    assert retention.purger_audio_orphelin(None) == 0
    assert retention.purger_audio_orphelin(str(tmp_path / "absent")) == 0
    assert retention.purger_audio_orphelin(str(tmp_path)) == 0


def test_a_file_that_cannot_be_erased_does_not_stop_the_others(tmp_path, monkeypatch):
    a = fichier(tmp_path, "a.audio", 30)
    b = fichier(tmp_path, "b.audio", 30)
    vrai = os.remove

    def remove(p):
        if str(p).endswith("a.audio"):
            raise PermissionError("verrouillé")
        vrai(p)

    monkeypatch.setattr(os, "remove", remove)
    assert retention.purger_audio_orphelin(str(tmp_path)) == 1
    assert a.exists() and not b.exists()


def test_nightly_task_uses_the_configured_directory(tmp_path, monkeypatch):
    from app.worker import purger_audio_orphelin_celery

    monkeypatch.setenv("AUDIO_TMP_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        vieux = fichier(tmp_path, "a.audio", 30)
        assert purger_audio_orphelin_celery() == 1
        assert not vieux.exists()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_the_log_never_names_a_patient(tmp_path, caplog):
    fichier(tmp_path, "a.audio", 30)
    with caplog.at_level("INFO"):
        retention.purger_audio_orphelin(str(tmp_path))
    assert "a.audio" not in caplog.text
