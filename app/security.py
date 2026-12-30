"""Passwords (scrypt), session tokens (JWT HS256: revocation through `ver`, duration bounded from the login through
`auth`), logged-in doctor (`current_doctor`, two-factor authentication required), Redis rate limiter and fingerprint of
the tokens sent by link."""

import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta

import jwt
import redis
from fastapi import Depends, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Doctor

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


# ---------- Passwords (scrypt, stdlib: no native dependency) ----------
SCRYPT_N = 2**14  # hashing cost (slow on purpose); the tests lower it (tests/conftest.py), never the application


def empreinte_jeton(jeton: str) -> str:
    """What is kept of a random token sent by link (forgotten password, document, appointment): 256 random bits, SHA-256
    is enough (no salt or slow hashing, it cannot be guessed)."""
    return hashlib.sha256(jeton.encode()).hexdigest()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=SCRYPT_N, r=8, p=1, dklen=32)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except ValueError:
        return False


# ---------- JWT ----------
def create_token(doctor: Doctor, connexion: int | None = None) -> str:
    """The token carries the doctor's session version: incrementing it revokes all their tokens at once. `auth` = login
    time (seconds), kept when the token is renewed: the session ends at the latest `session_max_heures` after (step
    14.3e). None = new login (password checked now)."""
    s = get_settings()
    maintenant = datetime.now(UTC)
    exp = maintenant + timedelta(minutes=s.access_token_minutes)
    auth = connexion if connexion is not None else int(maintenant.timestamp())
    return jwt.encode({"sub": str(doctor.id), "ver": doctor.session_version or 0, "auth": auth, "exp": exp},
                      s.secret_key, algorithm="HS256")


def connexion_du_jeton(token: str) -> int:
    """Login time of a token already checked by `current_doctor`."""
    return jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])["auth"]


def revoquer_sessions(doctor: Doctor) -> None:
    """Invalidates all the tokens already issued for this doctor (logout, password change, 2FA turned on)."""
    doctor.session_version = (doctor.session_version or 0) + 1


# Step 14.3e2: the only routes open to an account whose two-factor authentication is required but not on yet.
ROUTES_SANS_2FA = {"/api/auth/me", "/api/auth/2fa/setup", "/api/auth/2fa/enable", "/api/auth/logout", "/api/auth/refresh"}


def double_auth_exigee(doctor: Doctor) -> bool:
    s = get_settings()
    return s.double_auth_obligatoire and not s.demo_mode and not doctor.totp_enabled


def current_doctor(request: Request, token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Doctor:
    unauthorized = ErreurApi(status.HTTP_401_UNAUTHORIZED, "serveur.session_invalide",
                             headers={"WWW-Authenticate": "Bearer"})
    try:
        s = get_settings()
        payload = jwt.decode(token, s.secret_key, algorithms=["HS256"], options={"require": ["exp", "sub", "ver", "auth"]})
        doctor = db.get(Doctor, int(payload["sub"]))
        connexion = datetime.fromtimestamp(int(payload["auth"]), UTC)
    except (jwt.PyJWTError, KeyError, ValueError, TypeError, OverflowError, OSError):
        raise unauthorized from None
    if doctor is None or payload["ver"] != (doctor.session_version or 0):  # session revoked
        raise unauthorized
    if datetime.now(UTC) - connexion > timedelta(hours=s.session_max_heures):  # 14.3e : nouvelle connexion
        raise unauthorized
    if doctor.fermeture_demandee_le is not None:  # 18.7h: account closed (its sessions are already revoked: double safety)
        raise unauthorized
    if double_auth_exigee(doctor) and request.url.path not in ROUTES_SANS_2FA:
        raise ErreurApi(status.HTTP_403_FORBIDDEN, "serveur.double_auth_requise")
    return doctor


# ---------- Rate limiting (Redis: centralised for a multi-instance architecture) ----------
# Global connection to Redis (reused for every request). Short timeouts: without them, a Redis that no longer answers would
# block every connection forever instead of triggering the "fail-open" below.
redis_client = redis.from_url(get_settings().redis_url, decode_responses=True,
                              socket_connect_timeout=1, socket_timeout=1)

class RateLimiter:
    def __init__(self, max_calls: int, per_seconds: int, nom: str | None = None):
        """`nom`: a single counter per IP address for all the addresses of the route (16.5e3: document links, whose token
        changes with each link); otherwise one counter per path."""
        self.max_calls = max_calls
        self.per_seconds = per_seconds
        self.nom = nom

    def __call__(self, request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
            
        # Getting the IP (handle reverse proxies in production with FORWARDED_ALLOW_IPS)
        ip = request.client.host if request.client else "unknown"
        # Unique key per route and per IP
        key = f"rate_limit:{self.nom or request.url.path}:{ip}"
        
        try:
            # Increments the counter atomically in Redis
            current = redis_client.incr(key)
            
            if current == 1:
                # If this is the first request of the cycle, its lifetime (TTL) is set
                redis_client.expire(key, self.per_seconds)
                
            if current > self.max_calls:
                raise ErreurApi(status.HTTP_429_TOO_MANY_REQUESTS, "serveur.trop_requetes")
        except redis.RedisError:
            # If Redis goes down, the request is let through (fail-open)
            # so that doctors are not blocked by an infrastructure problem.
            pass

# Instantiation unchanged
login_limiter = RateLimiter(10, 60)
generate_limiter = RateLimiter(20, 60)