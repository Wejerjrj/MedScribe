"""Étape 14.3f : clé de chiffrement remplaçable sans perte, journaux et Redis sans donnée médicale.

Rotation : `ENCRYPTION_KEY` = clé actuelle (chiffre tout ce qui s'écrit), `ENCRYPTION_OLD_KEYS` = anciennes clés
(lecture seule) ; `python -m app.rotation_cles` rechiffre la base avec la clé actuelle, `--verifier` dit si une
ancienne clé peut être retirée."""

import inspect
import logging
import os

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from starlette.requests import Request

from app import rotation_cles
from app.config import Settings, get_settings
from app.database import Base, engine
from app.models import Doctor
from app.security import RateLimiter
from app.worker import celery_app
from tests.conftest import TEXTE, TRANSCRIPTION


@pytest.fixture
def cles(monkeypatch):
    """Change les clés du serveur pendant le test, comme un redémarrage avec un autre `.env`."""
    reglages = get_settings()

    def poser(actuelle: str, *anciennes: str) -> None:
        monkeypatch.setattr(reglages, "encryption_key", actuelle)
        monkeypatch.setattr(reglages, "encryption_old_keys", ",".join(anciennes))
    return poser


def _cle() -> str:
    return Fernet.generate_key().decode()


def _brut(table: str, colonne: str, ident: int):
    """Valeur telle qu'elle est écrite dans la base (jeton chiffré), sans passer par l'application."""
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT {colonne} FROM {table} WHERE id = :id"), {"id": ident}).scalar()


# ---------- Réglages ----------

def test_the_test_environment_draws_a_single_key():
    """18.5c : sans `tests/__init__.py`, `from tests.conftest import ...` rechargeait conftest sous un autre nom ; il
    tirait une 2e clé et une 2e base, et la sauvegarde relue après `get_settings.cache_clear()` devenait illisible."""
    import tests.conftest  # noqa: F401
    assert os.environ["ENCRYPTION_KEY"] == get_settings().encryption_key
    assert os.environ["DATABASE_URL"] == get_settings().database_url


def test_old_keys_are_read_after_the_current_key():
    actuelle, ancienne = _cle(), _cle()
    s = Settings(secret_key="x" * 48, encryption_key=actuelle, encryption_old_keys=f" {ancienne} , ")
    assert s.cles_chiffrement() == [actuelle, ancienne]
    assert Settings(secret_key="x" * 48, encryption_key=actuelle, encryption_old_keys="").cles_chiffrement() == [actuelle]


@pytest.mark.parametrize("anciennes", ["pas-une-cle", "MEME"])
def test_an_invalid_old_key_stops_the_server_at_startup(anciennes):
    actuelle = _cle()
    with pytest.raises(ValidationError, match="ENCRYPTION_OLD_KEYS"):
        Settings(secret_key="x" * 48, encryption_key=actuelle,
                 encryption_old_keys=actuelle if anciennes == "MEME" else anciennes)


def test_a_refused_setting_never_prints_its_value():
    """Une erreur de réglage au démarrage part dans le journal du serveur : jamais la clé ou le secret refusé."""
    actuelle = _cle()
    with pytest.raises(ValidationError) as erreur:
        Settings(secret_key="secret-trop-court", encryption_key=actuelle, encryption_old_keys=actuelle)
    assert "secret-trop-court" not in str(erreur.value) and actuelle not in str(erreur.value)


def test_example_env_documents_the_old_keys():
    from pathlib import Path
    exemple = (Path(__file__).parent.parent / ".env.example").read_text(encoding="utf-8")
    assert "ENCRYPTION_OLD_KEYS=" in exemple and "rotation_cles" in exemple


# ---------- Lecture avec les anciennes clés ----------

def test_data_written_with_the_old_key_stays_readable_and_new_writes_use_the_new_key(client, auth, cles):
    ancienne, nouvelle = get_settings().encryption_key, _cle()
    pid = client.post("/api/patients", json={"nom": "Cohen", "prenom": "Dana", "allergies": "Pénicilline"},
                      headers=auth).json()["id"]
    cles(nouvelle, ancienne)
    assert client.get(f"/api/patients/{pid}", headers=auth).json()["allergies"] == "Pénicilline"

    r = client.patch(f"/api/patients/{pid}/dossier", json={"champ": "allergies", "valeur": "Pénicilline, latex"}, headers=auth)
    assert r.status_code == 200, r.text
    assert Fernet(nouvelle.encode()).decrypt(_brut("patients", "allergies", pid).encode()) == "Pénicilline, latex".encode()


# ---------- Rechiffrement de la base ----------

def test_every_encrypted_column_is_known_to_the_rotation():
    noms = {f"{table.name}.{colonne.name}" for table, colonne in rotation_cles.colonnes_chiffrees()}
    assert {"patients.allergies", "patients.numero_identite", "consultations.transcription",
            "consultations.compte_rendu", "consultations.versions", "fichiers.contenu", "paquets_audio.contenu",
            "flux_audio.audio", "doctors.cle_audio", "doctors.totp_secret", "messages.texte"} <= noms
    assert "patients.nom" not in noms  # colonnes en clair : jamais touchées


def test_rotation_reencrypts_everything_then_the_old_key_can_be_removed(client, auth, patient, fake_llm, cles,
                                                                         capsys):
    pid = patient["id"]
    client.patch(f"/api/patients/{pid}/dossier", json={"champ": "allergies", "valeur": "Latex"}, headers=auth)
    cid = client.post(f"/api/patients/{pid}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    with Session(engine) as db:  # colonne binaire (clé de l'audio gardé sur le poste, 14.3b2)
        db.scalars(select(Doctor)).one().cle_audio = b"\x00cle-du-poste\xff"
        db.commit()

    ancienne, nouvelle = get_settings().encryption_key, _cle()
    cles(nouvelle, ancienne)
    avant = rotation_cles.rechiffrer(engine, verifier=True)
    assert avant.ancienne_cle >= 5 and avant.rechiffrees == 0 and avant.illisibles == 0 and not avant.ok
    assert rotation_cles.main(["--verifier"]) == 1
    assert "ancienne" in capsys.readouterr().out

    bilan = rotation_cles.rechiffrer(engine, lot=2)  # plusieurs lots par table
    assert (bilan.rechiffrees, bilan.ancienne_cle, bilan.illisibles, bilan.modifiees) == (avant.ancienne_cle, 0, 0, 0)
    assert bilan.ok

    cles(nouvelle)  # l'ancienne clé est retirée du .env
    assert rotation_cles.main(["--verifier"]) == 0
    assert "peut être retirée" in capsys.readouterr().out
    c = client.get(f"/api/consultations/{cid}", headers=auth).json()
    assert c["transcription"] == TRANSCRIPTION and c["compte_rendu"]["symptomes"] == ["Toux", "Fièvre"]
    p = client.get(f"/api/patients/{pid}", headers=auth).json()
    assert (p["allergies"], p["numero_identite"]) == ("Latex", "039337423")
    with Session(engine) as db:
        assert db.scalars(select(Doctor)).one().cle_audio == b"\x00cle-du-poste\xff"
    assert rotation_cles.rechiffrer(engine).rechiffrees == 0  # relancer ne change rien


def test_a_value_no_key_can_read_is_reported_and_never_touched(client, auth, patient):
    jeton = Fernet(_cle().encode()).encrypt(b"050-000-0000").decode()
    with engine.begin() as conn:
        conn.execute(text("UPDATE patients SET telephone = :t WHERE id = :id"), {"t": jeton, "id": patient["id"]})
    bilan = rotation_cles.rechiffrer(engine)
    assert bilan.illisibles == 1 and not bilan.ok
    assert _brut("patients", "telephone", patient["id"]) == jeton
    assert rotation_cles.main([]) == 1


def test_a_value_changed_during_the_rotation_is_not_overwritten(client, auth, patient, cles):
    pid = patient["id"]
    url = f"/api/patients/{pid}/dossier"
    client.patch(url, json={"champ": "allergies", "valeur": "Latex"}, headers=auth)
    cles(_cle(), get_settings().encryption_key)
    lu = _brut("patients", "allergies", pid)  # lu par la rotation...
    r = client.patch(url, json={"champ": "allergies", "valeur": "Latex, iode"}, headers=auth)  # ...le médecin corrige
    assert r.status_code == 200, r.text
    table = Base.metadata.tables["patients"]
    with engine.begin() as conn:
        assert not rotation_cles._remplacer(conn, table, table.c.allergies, pid, lu, "jeton-rechiffre")
        assert rotation_cles._remplacer(conn, table, table.c.allergies, pid, _brut("patients", "allergies", pid),
                                        _brut("patients", "allergies", pid))  # inchangée : remplacée
    assert client.get(f"/api/patients/{pid}", headers=auth).json()["allergies"] == "Latex, iode"


# ---------- Journaux ----------

def test_logged_exceptions_keep_their_type_and_place_but_never_their_message(caplog):
    nom, allergie = "Dana " + "Cohen", "allergie à la " + "pénicilline"
    try:
        try:
            raise KeyError(nom)
        except KeyError as e:
            raise ValueError(allergie) from e
    except ValueError:
        logging.getLogger("medscribe.test").exception("Échec du traitement.")
    logging.getLogger("medscribe.test").error("Audit impossible : %s", RuntimeError(allergie))
    journal = caplog.text
    assert "Échec du traitement." in journal and "KeyError" in journal and "ValueError" in journal
    assert "test_cles_chiffrement.py" in journal and "RuntimeError" in journal
    assert nom not in journal and allergie not in journal


def test_celery_task_failures_are_logged_without_the_exception_text(caplog):
    allergie = "allergie à la " + "pénicilline"
    try:
        raise ValueError(allergie)
    except ValueError as e:
        contexte = {"name": "transcrire_flux", "id": "1", "description": "raised unexpected", "exc": repr(e),
                    "traceback": "Traceback ... ValueError: " + allergie, "args": "(1, 2)", "kwargs": "{}"}
        logging.getLogger("celery.app.trace").error(  # noqa: G201 (écrit comme le fait Celery lui-même)
            "Task %(name)s[%(id)s] %(description)s: %(exc)s", contexte, exc_info=True)
    assert "transcrire_flux" in caplog.text and "ValueError" in caplog.text and allergie not in caplog.text


def test_access_log_lines_lose_their_search_terms(caplog):
    caplog.set_level(logging.INFO)
    logging.getLogger("uvicorn.access").info('%s - "%s %s HTTP/%s" %d', "10.0.0.1:5000", "GET",
                                             "/api/patients?q=Cohen&limit=20", "1.1", 200)
    assert '"GET /api/patients HTTP/1.1" 200' in caplog.text and "Cohen" not in caplog.text


def test_database_errors_never_show_their_parameters():
    assert engine.hide_parameters


def test_no_health_data_in_server_logs_during_a_consultation(client, auth, fake_llm, caplog):
    caplog.set_level(logging.INFO)
    pid = client.post("/api/patients", json={"nom": "Zylberstein", "prenom": "Orna", "numero_identite": "039337423",
                                             "allergies": "Latex"}, headers=auth).json()["id"]
    assert client.get("/api/patients", params={"q": "Zylberstein"}, headers=auth).status_code == 200
    cid = client.post(f"/api/patients/{pid}/consultations/text", json={**TEXTE, "consentement": "Orna Zylberstein"},
                      headers=auth).json()["id"]
    client.post(f"/api/consultations/{cid}/validate", headers=auth)
    assert client.get(f"/api/consultations/{cid}/pdf", headers=auth).status_code == 200
    serveur = "\n".join(caplog.handler.format(r) for r in caplog.records if not r.name.startswith("httpx"))
    assert "/api/patients" in serveur  # le journal du serveur a bien été lu
    for secret in ("Zylberstein", "Orna", "039337423", "Latex", "tousse", "Bronchite"):
        assert secret not in serveur, secret


# ---------- Redis ----------

def test_redis_only_receives_numbers_from_the_server():
    """Redis (file d'attente des tâches, compteurs) n'est pas chiffré : il ne doit voir que des numéros."""
    assert not celery_app.conf.result_backend  # aucun résultat de tâche gardé dans Redis
    for nom, tache in celery_app.tasks.items():
        if nom.startswith("celery."):
            continue
        for p in inspect.signature(tache.run).parameters.values():
            # Seul texte permis : le chemin du fichier audio temporaire (nom tiré au hasard par tempfile).
            assert p.annotation in (int, bool, list[int] | None) or p.name == "tmp_path", (nom, p.name)


def test_rate_limit_counters_hold_only_the_route_and_the_address(monkeypatch):
    from app import security
    vus = []

    class FauxRedis:
        def incr(self, cle):
            vus.append(cle)
            return 1

        def expire(self, *_):
            pass

    monkeypatch.setattr(security, "redis_client", FauxRedis())
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    RateLimiter(5, 60)(Request({"type": "http", "method": "POST", "path": "/api/zikaron", "query_string": b"q=Cohen",
                                "headers": [], "client": ("10.0.0.1", 5000)}))
    assert vus == ["rate_limit:/api/zikaron:10.0.0.1"]
