"""Étape 14.3e : authentification, sessions, en-têtes, TLS.

- La documentation interactive de l'API (/docs, /redoc, /openapi.json) n'est pas ouverte à tous : fermée par défaut,
  ouverte seulement en développement (`DOCS_API=true`).
- Derrière le proxy HTTPS de l'hébergeur, le serveur doit croire ses en-têtes (adresse du médecin, https) : sinon
  HSTS n'est jamais envoyé et les limites de débit comptent tous les médecins comme une seule adresse.
- En-têtes de sécurité complets.
- Une session finit au plus tard 12 h après la connexion, même renouvelée sans cesse (choix fait pendant l'absence
  du propriétaire, le 24/10, à confirmer)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database import SessionLocal
from app.main import app
from app.models import Doctor

RACINE = Path(__file__).parent.parent


def jeton(doctor_id: int, connexion_il_y_a: timedelta | None, **autres) -> dict:
    """Jeton signé comme le serveur, connexion faite il y a `connexion_il_y_a` (None = sans date de connexion)."""
    with SessionLocal() as db:
        version = db.get(Doctor, doctor_id).session_version or 0
    contenu = {"sub": str(doctor_id), "ver": version, "exp": datetime.now(UTC) + timedelta(minutes=10), **autres}
    if connexion_il_y_a is not None:
        contenu["auth"] = int((datetime.now(UTC) - connexion_il_y_a).timestamp())
    return {"Authorization": "Bearer " + jwt.encode(contenu, get_settings().secret_key, algorithm="HS256")}


def contenu(headers: dict) -> dict:
    return jwt.decode(headers["Authorization"].split()[1], options={"verify_signature": False})


# ---------- Documentation de l'API ----------

def test_api_documentation_is_closed_by_default(client):
    assert Settings.model_fields["docs_api"].default is False
    for chemin in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(chemin).status_code == 404, chemin


# ---------- Proxy HTTPS ----------

def test_trusted_proxy_addresses_are_configured_for_production():
    """uvicorn lit `FORWARDED_ALLOW_IPS` (adresse du proxy de l'hébergeur) : sans elle, `--proxy-headers` ne croit
    que 127.0.0.1, donc jamais le proxy d'un autre conteneur."""
    exemple = (RACINE / ".env.example").read_text(encoding="utf-8")
    assert "\nFORWARDED_ALLOW_IPS=" in exemple
    assert "--proxy-headers" in (RACINE / "Dockerfile").read_text(encoding="utf-8")
    compose = (RACINE / "docker-compose.yml").read_text(encoding="utf-8")
    debut = compose.index("\n  api:")
    assert "env_file: .env" in compose[debut:compose.index("\n  worker:", debut)]


def test_hsts_is_sent_over_https():
    with TestClient(app, base_url="https://testserver") as https:
        assert https.get("/api/health").headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


# ---------- En-têtes ----------

def test_security_headers(client):
    r = client.get("/")
    csp = r.headers["content-security-policy"]
    for directive in ("default-src 'self'", "object-src 'none'", "form-action 'self'", "frame-ancestors 'none'",
                      "base-uri 'none'"):
        assert directive in csp, directive
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp
    assert r.headers["cross-origin-opener-policy"] == "same-origin"
    assert r.headers["cross-origin-resource-policy"] == "same-origin"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"


# ---------- Durée maximale d'une session ----------

def test_session_lasts_at_most_12_hours_even_if_renewed(client, auth):
    assert Settings.model_fields["session_max_heures"].default == 12
    doctor_id = int(contenu(auth)["sub"])
    recent = jeton(doctor_id, timedelta(hours=11))
    assert client.get("/api/auth/me", headers=recent).status_code == 200
    trop_vieux = jeton(doctor_id, timedelta(hours=12, minutes=1))
    assert client.get("/api/auth/me", headers=trop_vieux).status_code == 401
    assert client.post("/api/auth/refresh", headers=trop_vieux).status_code == 401


def test_renewal_keeps_the_login_time(client, auth):
    doctor_id = int(contenu(auth)["sub"])
    ancien = jeton(doctor_id, timedelta(hours=5))
    r = client.post("/api/auth/refresh", headers=ancien)
    assert r.status_code == 200
    assert contenu({"Authorization": "Bearer " + r.json()["access_token"]})["auth"] == contenu(ancien)["auth"]


def test_login_starts_a_new_session(client, auth):
    connexion = contenu(auth)["auth"]
    assert abs(connexion - datetime.now(UTC).timestamp()) < 60


def test_token_without_login_time_is_refused(client, auth):
    """Jeton d'avant 14.3e (ou fabriqué sans date de connexion) : refusé, le médecin se reconnecte."""
    assert client.get("/api/auth/me", headers=jeton(int(contenu(auth)["sub"]), None)).status_code == 401
