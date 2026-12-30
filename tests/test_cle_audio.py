"""Step 14.3b2: the audio of a live listening kept on the computer (IndexedDB, 13.1c2) is ENCRYPTED there (AES-GCM, in the
browser). The key is specific to each doctor: drawn at random once, kept encrypted in the database (`doctors.cle_audio`),
given only to the logged-in doctor and never written on the computer. So a stolen computer lets nothing be read without
the doctor's password (and two-factor authentication).

The same key comes back at every login (automatic logout, password change...): the kept audio stays readable for "Resume"
after logging in again."""

import base64

from sqlalchemy import create_engine, text

from app.database import SessionLocal, engine
from app.models import Doctor
from tests.conftest import make_doctor
from tests.test_migration_israel import alembic, colonnes, monter

AVANT = "f0a1b2c3d4e5"  # last migration before 14.3b2


def cle(client, auth) -> bytes:
    r = client.get("/api/auth/cle-audio", headers=auth)
    assert r.status_code == 200, r.text
    return base64.b64decode(r.json()["cle"])


def test_key_is_given_only_to_a_logged_in_doctor(client):
    assert client.get("/api/auth/cle-audio").status_code == 401
    assert client.get("/api/auth/cle-audio", headers={"Authorization": "Bearer faux"}).status_code == 401


def test_key_is_random_256_bits_and_the_same_at_each_login(client, auth):
    premiere = cle(client, auth)
    assert len(premiere) == 32 and premiere != bytes(32)
    assert cle(client, auth) == premiere
    # New session (after an automatic logout, for example): same key, the kept audio stays readable.
    client.post("/api/auth/logout", headers=auth)
    r = client.post("/api/auth/login", data={"username": "doc@example.com", "password": "motdepasse-solide"})
    assert cle(client, {"Authorization": f"Bearer {r.json()['access_token']}"}) == premiere


def test_each_doctor_has_their_own_key(client, auth):
    autre = make_doctor(client, "autre@example.com")
    assert cle(client, auth) != cle(client, autre)


def test_a_revoked_session_gets_no_key(client, auth):
    cle(client, auth)
    client.post("/api/auth/logout", headers=auth)
    assert client.get("/api/auth/cle-audio", headers=auth).status_code == 401


def test_key_is_encrypted_in_the_database_and_never_cached(client, auth):
    r = client.get("/api/auth/cle-audio", headers=auth)
    assert r.headers["Cache-Control"] == "no-store"
    brute = base64.b64decode(r.json()["cle"])
    with engine.connect() as conn:
        en_base = bytes(conn.execute(text("SELECT cle_audio FROM doctors")).scalar_one())
    assert brute not in en_base and r.json()["cle"].encode() not in en_base
    with SessionLocal() as db:
        assert db.query(Doctor).one().cle_audio == brute


def test_key_is_never_replaced_once_created(client, auth):
    """Two tabs that ask for the key at the same time must not create two: the audio encrypted by the first would become
    unreadable. The key is written only if the doctor has none yet."""
    premiere = cle(client, auth)
    with SessionLocal() as db:
        db.query(Doctor).one().cle_audio = None
        db.commit()
    seconde = cle(client, auth)
    assert seconde != premiere and cle(client, auth) == seconde


# ---------- Migration ----------

def test_migration_adds_an_empty_key_column_and_back(tmp_path):
    chemin = tmp_path / "migration.db"
    monter(chemin, AVANT)
    moteur = create_engine(f"sqlite:///{chemin}")
    try:
        monter(chemin, "head")
        assert "cle_audio" in colonnes(moteur, "doctors")
        r = alembic(chemin, "check")
        assert r.returncode == 0, r.stdout + r.stderr
        r = alembic(chemin, "downgrade", AVANT)
        assert r.returncode == 0, r.stderr
        assert "cle_audio" not in colonnes(moteur, "doctors")
        monter(chemin, "head")
        assert "cle_audio" in colonnes(moteur, "doctors")
    finally:
        moteur.dispose()
