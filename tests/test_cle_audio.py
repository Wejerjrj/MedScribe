"""Étape 14.3b2 : l'audio d'une écoute en direct gardé sur le poste (IndexedDB, 13.1c2) y est CHIFFRÉ (AES-GCM, dans le
navigateur). La clé est propre à chaque médecin : tirée au hasard une fois, gardée chiffrée en base (`doctors.cle_audio`),
donnée seulement au médecin connecté et jamais écrite sur le poste. Un ordinateur volé ne laisse donc rien lire sans
le mot de passe (et la double authentification) du médecin.

La même clé revient à chaque connexion (déconnexion automatique, changement de mot de passe...) : l'audio gardé reste
lisible pour « Reprendre » après la reconnexion."""

import base64

from sqlalchemy import create_engine, text

from app.database import SessionLocal, engine
from app.models import Doctor
from tests.conftest import make_doctor
from tests.test_migration_israel import alembic, colonnes, monter

AVANT = "f0a1b2c3d4e5"  # dernière migration d'avant 14.3b2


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
    # Nouvelle session (après une déconnexion automatique, par exemple) : même clé, l'audio gardé reste lisible.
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
    """Deux onglets qui demandent la clé en même temps ne doivent pas en créer deux : l'audio chiffré par le premier
    deviendrait illisible. La clé n'est écrite que si le médecin n'en a pas encore."""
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
