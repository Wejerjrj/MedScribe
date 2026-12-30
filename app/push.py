"""Notifications on the doctor's devices (step 18.7g): iPhone with the site installed (iOS 16.4 and later), Android,
computer. Web Push protocol: RFC 8291 encryption (aes128gcm) and RFC 8292 VAPID signature, written with `cryptography` and
PyJWT (already there; checked against the official example of the RFC in the tests).

A notification NEVER says anything medical or personal: the service that carries it (Apple, Google, Mozilla, Microsoft) sees
only an encrypted message, and the phone's lock screen only a text such as "New appointment booked online". The server calls
only these known services (`adresse_permise`): an address given by the browser cannot make it call an internal machine.

Settings: `VAPID_CLE_PRIVEE` (empty = notifications off; `python -m app.push` draws one) and `VAPID_CONTACT`.
"""

import base64
import hashlib
import json
import logging
import os
import sys
import time
from urllib.parse import urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy.orm import Session

from app.config import get_settings
from app.i18n import t
from app.models import AbonnementPush, Doctor

log = logging.getLogger("medscribe.push")

# What can be announced: text (key written in full, test_langues) and screen opened when it is tapped.
SUJETS = {"rdv": ("push.rdv", "/#/agenda"), "courriel": ("push.courriel", "/#/messagerie"),
          "brouillon": ("push.brouillon", "/#/"), "demande_patient": ("push.demande_patient", "/#/")}
SERVICES = {"web.push.apple.com", "fcm.googleapis.com", "updates.push.services.mozilla.com"}
SERVICES_SUFFIXE = (".notify.windows.com",)  # Edge (WNS): one name per region
ABONNEMENTS_MAX = 10  # devices of a single doctor
DUREE_VIE_S = 24 * 3600  # a message not delivered after 24 h is no longer of interest
TAILLE_ENREGISTREMENT = 4096


def _b64(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).decode().rstrip("=")


def de_b64(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def _publique(cle: ec.EllipticCurvePrivateKey) -> bytes:
    return cle.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def chiffrer(texte: bytes, p256dh: bytes, auth: bytes, *, cle_ephemere: ec.EllipticCurvePrivateKey | None = None,
             sel: bytes | None = None) -> bytes:
    """Encrypted body of a message (RFC 8291: a new key and salt per message; fixing them is for the tests). The device's
    key is checked on the P-256 curve (ValueError otherwise, RFC 8291 §7)."""
    cle_ephemere = cle_ephemere or ec.generate_private_key(ec.SECP256R1())
    sel = sel or os.urandom(16)
    appareil = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), p256dh)
    emetteur = _publique(cle_ephemere)
    secret = cle_ephemere.exchange(ec.ECDH(), appareil)
    ikm = HKDF(SHA256(), 32, auth, b"WebPush: info\x00" + p256dh + emetteur).derive(secret)
    cek = HKDF(SHA256(), 16, sel, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(SHA256(), 12, sel, b"Content-Encoding: nonce\x00").derive(ikm)
    if len(texte) + 1 + 16 > TAILLE_ENREGISTREMENT:
        raise ValueError("message trop long pour un seul enregistrement")
    chiffre = AESGCM(cek).encrypt(nonce, texte + b"\x02", None)  # 0x02 : dernier (et seul) enregistrement
    return sel + TAILLE_ENREGISTREMENT.to_bytes(4, "big") + bytes([len(emetteur)]) + emetteur + chiffre


def entete_vapid(adresse: str, cle: ec.EllipticCurvePrivateKey, contact: str, maintenant: float | None = None) -> str:
    """`Authorization` header (RFC 8292): ES256 token for the service's origin, valid for 12 h."""
    morceaux = urlsplit(adresse)
    exp = int(maintenant if maintenant is not None else time.time()) + 12 * 3600
    jeton = jwt.encode({"aud": f"{morceaux.scheme}://{morceaux.netloc}", "exp": exp, "sub": contact}, cle,
                       algorithm="ES256")
    return f"vapid t={jeton}, k={_b64(_publique(cle))}"


def adresse_permise(adresse: str) -> bool:
    """HTTPS to a known notification service, without port or credentials: never another machine."""
    try:
        morceaux = urlsplit(adresse)
        port = morceaux.port
    except ValueError:
        return False
    hote = morceaux.hostname or ""
    return (morceaux.scheme == "https" and port is None and not morceaux.username and len(adresse) <= 1000
            and (hote in SERVICES or hote.endswith(SERVICES_SUFFIXE)))


def cle_serveur() -> ec.EllipticCurvePrivateKey | None:
    brut = get_settings().vapid_cle_privee
    return ec.derive_private_key(int.from_bytes(de_b64(brut), "big"), ec.SECP256R1()) if brut else None


def cle_publique() -> str | None:
    """Key the browser gives the notification service when subscribing; None: notifications off."""
    cle = cle_serveur()
    return _b64(_publique(cle)) if cle else None


def empreinte(adresse: str) -> str:
    return hashlib.sha256(adresse.encode()).hexdigest()


def cles_valides(p256dh: str, auth: str) -> bool:
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), de_b64(p256dh))
        return len(de_b64(auth)) == 16
    except (ValueError, TypeError):
        return False


def _poster(adresse: str, corps: bytes, entetes: dict[str, str]) -> int:
    return httpx.post(adresse, content=corps, headers=entetes, timeout=10).status_code


def envoyer(db: Session, doctor_id: int, sujet: str) -> int:
    """Warns all the doctor's devices; returns the number of messages accepted. An unsubscribed device (404 / 410) is
    forgotten; an outage of the service never raises (the notification is a bonus, the action is already done)."""
    cle = cle_serveur()
    abonnements = db.query(AbonnementPush).filter_by(doctor_id=doctor_id).all() if cle else []
    if not abonnements:
        return 0
    medecin = db.get(Doctor, doctor_id)
    cle_texte, lien = SUJETS[sujet]
    message = json.dumps({"titre": "MedScribe", "texte": t(cle_texte, medecin.langue), "lien": lien},
                         ensure_ascii=False).encode()
    contact = get_settings().vapid_contact
    acceptes = 0
    for a in abonnements:
        if not adresse_permise(a.endpoint):  # checked again at every sending
            continue
        try:
            corps = chiffrer(message, de_b64(a.p256dh), de_b64(a.auth))
            statut = _poster(a.endpoint, corps, {
                "Authorization": entete_vapid(a.endpoint, cle, contact), "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream", "TTL": str(DUREE_VIE_S), "Urgency": "normal"})
        except Exception:
            log.warning("Notification non envoyée (service injoignable).")
            continue
        if statut in (404, 410):
            db.delete(a)
        elif 200 <= statut < 300:
            acceptes += 1
        else:
            log.warning("Notification refusée par le service (%s).", statut)
    db.commit()
    return acceptes


def prevenir(doctor_id: int, sujet: str) -> None:
    """To call AFTER the action's commit: sent by the worker, never blocking."""
    if not get_settings().vapid_cle_privee:
        return
    try:
        from app.worker import envoyer_notification_celery

        envoyer_notification_celery.delay(doctor_id, list(SUJETS).index(sujet))  # Redis: numbers only
    except Exception:
        log.warning("Notification non mise en file d'attente.")


if __name__ == "__main__":  # python -m app.push: a new key pair, to put in the .env
    nouvelle = ec.generate_private_key(ec.SECP256R1())
    print("VAPID_CLE_PRIVEE=" + _b64(nouvelle.private_numbers().private_value.to_bytes(32, "big")))
    sys.exit(0)
