"""Chiffrement au repos des champs sensibles (Fernet = AES-128-CBC + HMAC).

Les colonnes déclarées avec ces types sont chiffrées avant d'être écrites en base
et déchiffrées à la lecture : un dump de la base ne révèle pas leur contenu.

Rotation (étape 14.3f) : la clé actuelle (ENCRYPTION_KEY) chiffre, les anciennes (ENCRYPTION_OLD_KEYS) relisent
encore ce qu'elles ont chiffré, jusqu'au rechiffrement de la base par `python -m app.rotation_cles`.

Fichiers (étape 14.3f2) : `FichierChiffre` / `lire_chiffre` pour l'audio qui attend le worker sur le disque.
Empreinte de l'adresse e-mail du patient (étape 16.5b) : `empreinte_email` / `empreintes_email`.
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


# ---------- Fichiers chiffrés sur le disque (étape 14.3f2) ----------
#
# L'audio d'une consultation envoyée en un seul fichier attend le worker dans `AUDIO_TMP_DIR` (volume partagé par
# deux conteneurs). Format : `ENTETE_AUDIO`, puis une clé AES-256 tirée au hasard pour CE fichier, chiffrée par la clé
# du serveur (Fernet : les anciennes clés la relisent encore pendant une rotation), puis l'audio en morceaux AES-GCM
# (4 octets de longueur + morceau chiffré). Le nonce de chaque morceau = son numéro + « dernier ou non » : un morceau
# changé, retiré, déplacé ou ajouté après le dernier rend tout le fichier illisible. La clé ne sert qu'une fois, le
# numéro suffit donc comme nonce. Écrit et relu par morceaux : jamais un octet de son en clair sur le disque.

ENTETE_AUDIO = b"MSA\x01"  # « MedScribe audio », version 1
MORCEAU_AUDIO = 1024 * 1024


class FichierIllisible(ValueError):
    """Fichier chiffré modifié, coupé, en clair, ou dont la clé n'est plus connue du serveur."""


def _nonce(numero: int, dernier: bool) -> bytes:
    return numero.to_bytes(11, "big") + (b"\x01" if dernier else b"\x00")


class FichierChiffre:
    """Chiffre ce qui est écrit dans `f`, morceau par morceau ; `close()` écrit le dernier morceau (même vide) puis
    ferme `f`. Sans `close()`, le fichier reste illisible (coupé) : il ne doit alors qu'être effacé."""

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
        """Comme un fichier : rend le nombre d'octets reçus (`zipfile` s'en sert pour suivre sa position)."""
        self._tampon += donnees
        # Strictement plus d'un morceau : il en reste toujours un (même vide) pour être marqué « dernier » à la fin.
        while len(self._tampon) > MORCEAU_AUDIO:
            self._morceau(self._tampon[:MORCEAU_AUDIO], dernier=False)
            self._tampon = self._tampon[MORCEAU_AUDIO:]
        return len(donnees)

    def flush(self) -> None:
        """Rien à faire : un morceau est écrit dès qu'il est plein (appelé par `zipfile`, étape 19.7)."""

    def close(self) -> None:
        if not self._ferme:
            self._ferme = True
            self._morceau(self._tampon, dernier=True)
            self._tampon = b""
        self._f.close()


def lire_chiffre(chemin: str | os.PathLike) -> bytes:
    """Contenu d'un fichier écrit par `FichierChiffre`, déchiffré en mémoire seulement. `FichierIllisible` sinon."""
    return b"".join(morceaux_dechiffres(chemin))


def morceaux_dechiffres(chemin: str | os.PathLike) -> Iterator[bytes]:
    """Le même contenu, morceau par morceau, sans jamais tout tenir en mémoire (gros fichiers : export du cabinet,
    19.7). Chaque morceau est vérifié avant d'être rendu ; un fichier coupé, modifié ou réordonné lève
    `FichierIllisible` au morceau fautif (ce qui a été rendu avant était intact)."""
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


# ---------- Empreinte de l'adresse e-mail du patient (étape 16.5b) ----------
#
# L'adresse est chiffrée (Fernet : jamais deux fois le même jeton), donc introuvable par une requête. L'empreinte HMAC
# permet de retrouver le patient qui écrit au cabinet (16.5c) sans rien déchiffrer. Elle mêle le médecin à l'adresse :
# dans une copie de la base, la même adresse chez deux médecins donne deux empreintes (patients non reliables). Clé tirée
# de chaque clé de chiffrement : pendant une rotation, la recherche essaie toutes les clés connues, puis
# `python -m app.rotation_cles` recalcule les empreintes avec la clé actuelle (pas de nouveau secret à garder).


def normaliser_email(email: str | None) -> str | None:
    """Forme de comparaison : sans espaces autour, en minuscules ; None si vide."""
    email = (email or "").strip().lower()
    return email or None


def _cle_empreinte(cle: str) -> bytes:
    return hashlib.sha256(b"empreinte-email|" + cle.encode()).digest()


def empreinte_email(doctor_id: int, email: str | None, cle: str | None = None) -> str | None:
    """Empreinte avec la clé actuelle (ou `cle`) ; None sans adresse."""
    email = normaliser_email(email)
    if email is None:
        return None
    cle = cle or get_settings().cles_chiffrement()[0]
    return hmac.new(_cle_empreinte(cle), f"{doctor_id}|{email}".encode(), hashlib.sha256).hexdigest()


def empreintes_email(doctor_id: int, email: str | None) -> list[str]:
    """Empreintes avec chaque clé connue (actuelle d'abord) : la recherche marche aussi pendant une rotation."""
    if normaliser_email(email) is None:
        return []
    return [empreinte_email(doctor_id, email, cle) for cle in get_settings().cles_chiffrement()]
