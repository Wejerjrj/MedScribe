"""Chiffrement au repos des champs sensibles (Fernet = AES-128-CBC + HMAC).

Les colonnes déclarées avec ces types sont chiffrées avant d'être écrites en base
et déchiffrées à la lecture : un dump de la base ne révèle pas leur contenu.

Rotation (étape 14.3f) : la clé actuelle (ENCRYPTION_KEY) chiffre, les anciennes (ENCRYPTION_OLD_KEYS) relisent
encore ce qu'elles ont chiffré, jusqu'au rechiffrement de la base par `python -m app.rotation_cles`.
"""

import json

from cryptography.fernet import Fernet, MultiFernet
from sqlalchemy.types import LargeBinary, Text, TypeDecorator

from app.config import get_settings

_cache: tuple[tuple[str, ...], Fernet, MultiFernet] | None = None


def cles() -> tuple[Fernet, MultiFernet]:
    """(clé actuelle seule, toutes les clés). Refaites si les réglages changent (tests, outil de rotation)."""
    global _cache
    noms = tuple(get_settings().cles_chiffrement())
    if _cache is None or _cache[0] != noms:
        fernets = [Fernet(c.encode()) for c in noms]
        _cache = (noms, fernets[0], MultiFernet(fernets))
    return _cache[1], _cache[2]


def _f() -> MultiFernet:
    """Chiffre avec la clé actuelle, déchiffre avec n'importe laquelle des clés connues."""
    return cles()[1]


class EncryptedText(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else _f().encrypt(value.encode()).decode()

    def process_result_value(self, value, dialect):
        return None if value is None else _f().decrypt(value.encode()).decode()


class EncryptedBytes(TypeDecorator):
    """Fichier (PDF...) chiffré tel quel : le jeton Fernet (≈ +33 %) est stocké en binaire."""

    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else _f().encrypt(bytes(value))

    def process_result_value(self, value, dialect):
        return None if value is None else _f().decrypt(bytes(value))


class EncryptedJSON(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return _f().encrypt(json.dumps(value, ensure_ascii=False).encode()).decode()

    def process_result_value(self, value, dialect):
        return None if value is None else json.loads(_f().decrypt(value.encode()).decode())
