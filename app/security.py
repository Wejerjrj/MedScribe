"""Mots de passe (scrypt), jetons de session (JWT HS256 : révocation par `ver`, durée bornée depuis la
connexion par `auth`), médecin connecté (`current_doctor`, double authentification obligatoire), limiteur de débit
Redis et empreinte des jetons envoyés par lien."""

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


# ---------- Mots de passe (scrypt, stdlib : aucune dépendance native) ----------
SCRYPT_N = 2**14  # coût du hachage (lent exprès) ; les tests le baissent (tests/conftest.py), jamais l'application


def empreinte_jeton(jeton: str) -> str:
    """Ce qu'on garde d'un jeton aléatoire envoyé par lien (mot de passe oublié, document, rendez-vous) : 256 bits
    tirés au hasard, SHA-256 suffit (pas de sel ni de hachage lent, il ne se devine pas)."""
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
    """Le jeton porte la version de session du médecin : l'incrémenter révoque tous ses jetons d'un coup. `auth` =
    heure de la connexion (secondes), gardée quand le jeton est renouvelé : la session finit au plus tard
    `session_max_heures` après (étape 14.3e). None = nouvelle connexion (mot de passe vérifié maintenant)."""
    s = get_settings()
    maintenant = datetime.now(UTC)
    exp = maintenant + timedelta(minutes=s.access_token_minutes)
    auth = connexion if connexion is not None else int(maintenant.timestamp())
    return jwt.encode({"sub": str(doctor.id), "ver": doctor.session_version or 0, "auth": auth, "exp": exp},
                      s.secret_key, algorithm="HS256")


def connexion_du_jeton(token: str) -> int:
    """Heure de la connexion d'un jeton déjà vérifié par `current_doctor`."""
    return jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])["auth"]


def revoquer_sessions(doctor: Doctor) -> None:
    """Invalide tous les jetons déjà émis pour ce médecin (déconnexion, changement de mot de passe, 2FA activée)."""
    doctor.session_version = (doctor.session_version or 0) + 1


# Étape 14.3e2 : seules routes ouvertes à un compte dont la double authentification est exigée mais pas encore activée.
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
    if doctor is None or payload["ver"] != (doctor.session_version or 0):  # session révoquée
        raise unauthorized
    if datetime.now(UTC) - connexion > timedelta(hours=s.session_max_heures):  # 14.3e : nouvelle connexion
        raise unauthorized
    if doctor.fermeture_demandee_le is not None:  # 18.7h : compte fermé (ses sessions sont déjà révoquées : double sécurité)
        raise unauthorized
    if double_auth_exigee(doctor) and request.url.path not in ROUTES_SANS_2FA:
        raise ErreurApi(status.HTTP_403_FORBIDDEN, "serveur.double_auth_requise")
    return doctor


# ---------- Limitation de débit (Redis : centralisé pour architecture multi-instances) ----------
# Connexion globale à Redis (réutilisée pour chaque requête). Délais courts : sans eux, un Redis qui ne répond plus
# bloquerait chaque connexion indéfiniment au lieu de déclencher le « fail-open » ci-dessous.
redis_client = redis.from_url(get_settings().redis_url, decode_responses=True,
                              socket_connect_timeout=1, socket_timeout=1)

class RateLimiter:
    def __init__(self, max_calls: int, per_seconds: int, nom: str | None = None):
        """`nom` : un seul compteur par adresse IP pour toutes les adresses de la route (16.5e3 : liens des documents,
        dont le jeton change à chaque lien) ; sinon un compteur par chemin."""
        self.max_calls = max_calls
        self.per_seconds = per_seconds
        self.nom = nom

    def __call__(self, request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
            
        # Récupération de l'IP (gérer les reverse proxy en production avec FORWARDED_ALLOW_IPS)
        ip = request.client.host if request.client else "unknown"
        # Clé unique par route et par IP
        key = f"rate_limit:{self.nom or request.url.path}:{ip}"
        
        try:
            # Incrémente le compteur atomiquement dans Redis
            current = redis_client.incr(key)
            
            if current == 1:
                # Si c'est la première requête du cycle, on définit sa durée de vie (TTL)
                redis_client.expire(key, self.per_seconds)
                
            if current > self.max_calls:
                raise ErreurApi(status.HTTP_429_TOO_MANY_REQUESTS, "serveur.trop_requetes")
        except redis.RedisError:
            # Si Redis tombe en panne, on laisse passer la requête (Fail-Open)
            # pour ne pas bloquer les médecins à cause d'un souci d'infrastructure.
            pass

# Instanciation inchangée
login_limiter = RateLimiter(10, 60)
generate_limiter = RateLimiter(20, 60)