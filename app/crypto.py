"""Chiffrement au repos des champs sensibles (Fernet = AES-128-CBC + HMAC).

Les colonnes déclarées avec ces types sont chiffrées avant d'être écrites en base
et déchiffrées à la lecture : un dump de la base ne révèle pas leur contenu.
Pour une rotation de clé, remplacer Fernet par MultiFernet.
"""

import json

from cryptography.fernet import Fernet
from sqlalchemy.types import LargeBinary, Text, TypeDecorator

from app.config import get_settings

_fernet: Fernet | None = None


def _f() -> Fernet:
    global _fernet
    if _fernet is None:
        _fernet = Fernet(get_settings().encryption_key.encode())
    return _fernet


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
