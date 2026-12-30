"""Encryption at rest of the sensitive fields (Fernet = AES-128-CBC + HMAC).

Columns declared with these types are encrypted before being written to the database and decrypted when read: a dump of the
database does not reveal their content.

Rotation (step 14.3f): the current key (ENCRYPTION_KEY) encrypts, the old ones (ENCRYPTION_OLD_KEYS) still read what they
encrypted, until the database is re-encrypted by `python -m app.rotation_cles`.

Files (step 14.3f2): `FichierChiffre` / `lire_chiffre` for the audio that waits for the worker on disk.
Fingerprint of the patient's e-mail address (step 16.5b): `empreinte_email` / `empreintes_email`.
"""

import hashlib
import hmac
import json
import os
from collections.abc import Iterator
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy.types import LargeBinary, Text, TypeDecorator

from app.config import get_settings

_cache: tuple[tuple[str, ...], Fernet, MultiFernet] | None = None


def cles() -> tuple[Fernet, MultiFernet]:
    """(current key only, all keys). Rebuilt if the settings change (tests, rotation tool)."""
    global _cache
    noms = tuple(get_settings().cles_chiffrement())
    if _cache is None or _cache[0] != noms:
        fernets = [Fernet(c.encode()) for c in noms]
        _cache = (noms, fernets[0], MultiFernet(fernets))
    return _cache[1], _cache[2]


def _f() -> MultiFernet:
    """Encrypts with the current key, decrypts with any of the known keys."""
    return cles()[1]


class EncryptedText(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else _f().encrypt(value.encode()).decode()

    def process_result_value(self, value, dialect):
        return None if value is None else _f().decrypt(value.encode()).decode()


class EncryptedBytes(TypeDecorator):
    """File (PDF...) encrypted as it is: the Fernet token (≈ +33%) is stored as binary."""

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


# ---------- Encrypted files on disk (step 14.3f2) ----------
#
# The audio of a consultation sent as a single file waits for the worker in `AUDIO_TMP_DIR` (a volume shared by two
# containers). Format: `ENTETE_AUDIO`, then a random AES-256 key for THIS file, encrypted by the server key (Fernet: old keys
# still read it during a rotation), then the audio in AES-GCM chunks (4 bytes of length + encrypted chunk). The nonce of each
# chunk = its number + "last or not": a chunk changed, removed, moved or added after the last one makes the whole file
# unreadable. The key is used only once, so the number is enough as a nonce. Written and read chunk by chunk: never a byte of
# sound in clear text on disk.

ENTETE_AUDIO = b"MSA\x01"  # « MedScribe audio », version 1
MORCEAU_AUDIO = 1024 * 1024


class FichierIllisible(ValueError):
    """Encrypted file that was changed, cut, is in clear text, or whose key the server no longer knows."""


def _nonce(numero: int, dernier: bool) -> bytes:
    return numero.to_bytes(11, "big") + (b"\x01" if dernier else b"\x00")


class FichierChiffre:
    """Encrypts what is written to `f`, chunk by chunk; `close()` writes the last chunk (even empty) and then closes `f`.
    Without `close()`, the file stays unreadable (cut): it must then only be erased."""

    def __init__(self, f: BinaryIO):
        cle = AESGCM.generate_key(bit_length=256)
        self._f, self._aead, self._tampon, self._numero, self._ferme = f, AESGCM(cle), b"", 0, False
        enveloppe = _f().encrypt(cle)
        f.write(ENTETE_AUDIO + len(enveloppe).to_bytes(2, "big") + enveloppe)

    def _morceau(self, donnees: bytes, dernier: bool) -> None:
        chiffre = self._aead.encrypt(_nonce(self._numero, dernier), donnees, ENTETE_AUDIO)
        self._f.write(len(chiffre).to_bytes(4, "big") + chiffre)
        self._numero += 1

    def write(self, donnees: bytes) -> int:
        """Like a file: returns the number of bytes received (`zipfile` uses it to track its position)."""
        self._tampon += donnees
        # Strictly more than one chunk: there is always one left (even empty) to be marked "last" at the end.
        while len(self._tampon) > MORCEAU_AUDIO:
            self._morceau(self._tampon[:MORCEAU_AUDIO], dernier=False)
            self._tampon = self._tampon[MORCEAU_AUDIO:]
        return len(donnees)

    def flush(self) -> None:
        """Nothing to do: a chunk is written as soon as it is full (called by `zipfile`, step 19.7)."""

    def close(self) -> None:
        if not self._ferme:
            self._ferme = True
            self._morceau(self._tampon, dernier=True)
            self._tampon = b""
        self._f.close()


def lire_chiffre(chemin: str | os.PathLike) -> bytes:
    """Content of a file written by `FichierChiffre`, decrypted in memory only. `FichierIllisible` otherwise."""
    return b"".join(morceaux_dechiffres(chemin))


def morceaux_dechiffres(chemin: str | os.PathLike) -> Iterator[bytes]:
    """The same content, chunk by chunk, without ever holding it all in memory (large files: practice export, 19.7). Each
    chunk is checked before it is returned; a file that was cut, changed or reordered raises `FichierIllisible` at the
    faulty chunk (what was returned before was intact)."""
    with open(chemin, "rb") as f:
        taille = os.fstat(f.fileno()).st_size
        tete = f.read(len(ENTETE_AUDIO) + 2)
        if not tete.startswith(ENTETE_AUDIO) or len(tete) < len(ENTETE_AUDIO) + 2:
            raise FichierIllisible("format inconnu")
        longueur = int.from_bytes(tete[-2:], "big")
        enveloppe = f.read(longueur)
        try:
            cle = _f().decrypt(enveloppe)
        except InvalidToken:
            raise FichierIllisible("clé du fichier illisible") from None
        if len(cle) != 32 or len(enveloppe) != longueur:
            raise FichierIllisible("clé du fichier illisible")
        aead, numero = AESGCM(cle), 0
        while True:
            entete = f.read(4)
            if len(entete) < 4:
                raise FichierIllisible("fichier coupé")
            longueur = int.from_bytes(entete, "big")
            chiffre = f.read(longueur)
            if len(chiffre) != longueur:
                raise FichierIllisible("fichier coupé")
            dernier = f.tell() == taille
            try:
                morceau = aead.decrypt(_nonce(numero, dernier), chiffre, ENTETE_AUDIO)
            except InvalidTag:
                raise FichierIllisible("morceau modifié, déplacé ou en trop") from None
            yield morceau
            if dernier:
                return
            numero += 1


# ---------- Fingerprint of the patient's e-mail address (step 16.5b) ----------
#
# The address is encrypted (Fernet: never the same token twice), so a query cannot find it. The HMAC fingerprint makes it
# possible to find the patient who writes to the practice (16.5c) without decrypting anything. It mixes the doctor with the
# address: in a copy of the database, the same address at two doctors gives two fingerprints (patients cannot be linked). The
# key is derived from each encryption key: during a rotation, the lookup tries every known key, then `python -m
# app.rotation_cles` recomputes the fingerprints with the current key (no new secret to keep).


def normaliser_email(email: str | None) -> str | None:
    """Forme de comparaison : sans espaces autour, en minuscules ; None si vide."""
    email = (email or "").strip().lower()
    return email or None


def _cle_empreinte(cle: str) -> bytes:
    return hashlib.sha256(b"empreinte-email|" + cle.encode()).digest()


def empreinte_email(doctor_id: int, email: str | None, cle: str | None = None) -> str | None:
    """Fingerprint with the current key (or `cle`); None without an address."""
    email = normaliser_email(email)
    if email is None:
        return None
    cle = cle or get_settings().cles_chiffrement()[0]
    return hmac.new(_cle_empreinte(cle), f"{doctor_id}|{email}".encode(), hashlib.sha256).hexdigest()


def empreintes_email(doctor_id: int, email: str | None) -> list[str]:
    """Fingerprints with every known key (current first): the lookup also works during a rotation."""
    if normaliser_email(email) is None:
        return []
    return [empreinte_email(doctor_id, email, cle) for cle in get_settings().cles_chiffrement()]
