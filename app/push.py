"""Notifications sur les appareils du médecin (étape 18.7g) : iPhone avec le site installé (iOS 16.4 et plus), Android,
ordinateur. Protocole Web Push : chiffrement RFC 8291 (aes128gcm) et signature VAPID RFC 8292, écrits avec
`cryptography` et PyJWT (déjà là ; vérifiés sur l'exemple officiel de la RFC dans les tests).

Une notification ne dit JAMAIS rien de médical ni de nominatif : le service qui la transporte (Apple, Google,
Mozilla, Microsoft) ne voit qu'un message chiffré, et l'écran verrouillé du téléphone qu'un texte comme « Nouveau
rendez-vous pris en ligne ». Le serveur n'appelle que ces services connus (`adresse_permise`) : une adresse donnée
par le navigateur ne peut pas lui faire appeler une machine interne.

Réglages : `VAPID_CLE_PRIVEE` (vide = notifications coupées ; `python -m app.push` en tire une) et `VAPID_CONTACT`.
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

# Ce qui peut être annoncé : texte (clé écrite en toutes lettres, test_langues) et écran ouvert quand on la touche.
SUJETS = {"rdv": ("push.rdv", "/#/agenda"), "courriel": ("push.courriel", "/#/messagerie"),
          "brouillon": ("push.brouillon", "/#/"), "demande_patient": ("push.demande_patient", "/#/")}
SERVICES = {"web.push.apple.com", "fcm.googleapis.com", "updates.push.services.mozilla.com"}
SERVICES_SUFFIXE = (".notify.windows.com",)  # Edge (WNS) : un nom par région
ABONNEMENTS_MAX = 10  # appareils d'un même médecin
DUREE_VIE_S = 24 * 3600  # un message pas encore remis après 24 h n'a plus d'intérêt
TAILLE_ENREGISTREMENT = 4096


def _b64(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).decode().rstrip("=")


def de_b64(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def _publique(cle: ec.EllipticCurvePrivateKey) -> bytes:
    return cle.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def chiffrer(texte: bytes, p256dh: bytes, auth: bytes, *, cle_ephemere: ec.EllipticCurvePrivateKey | None = None,
             sel: bytes | None = None) -> bytes:
    """Corps chiffré d'un message (RFC 8291 : une clé et un sel neufs par message ; les fixer sert aux tests). La clé
    de l'appareil est vérifiée sur la courbe P-256 (ValueError sinon, RFC 8291 §7)."""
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
    """En-tête `Authorization` (RFC 8292) : jeton ES256 pour l'origine du service, valable 12 h."""
    morceaux = urlsplit(adresse)
    exp = int(maintenant if maintenant is not None else time.time()) + 12 * 3600
    jeton = jwt.encode({"aud": f"{morceaux.scheme}://{morceaux.netloc}", "exp": exp, "sub": contact}, cle,
                       algorithm="ES256")
    return f"vapid t={jeton}, k={_b64(_publique(cle))}"


def adresse_permise(adresse: str) -> bool:
    """HTTPS vers un service de notification connu, sans port ni identifiant : jamais une autre machine."""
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
    """Clé que le navigateur donne au service de notification en s'abonnant ; None : notifications coupées."""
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
    """Prévient tous les appareils du médecin ; rend le nombre de messages acceptés. Un appareil désabonné (404 /
    410) est oublié ; une panne du service ne lève jamais (la notification est un plus, l'action est déjà faite)."""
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
        if not adresse_permise(a.endpoint):  # revérifié à chaque envoi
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
    """À appeler APRÈS le commit de l'action : envoi par le worker, jamais bloquant."""
    if not get_settings().vapid_cle_privee:
        return
    try:
        from app.worker import envoyer_notification_celery

        envoyer_notification_celery.delay(doctor_id, list(SUJETS).index(sujet))  # Redis : des numéros seulement
    except Exception:
        log.warning("Notification non mise en file d'attente.")


if __name__ == "__main__":  # python -m app.push : une nouvelle paire de clés, à mettre dans le .env
    nouvelle = ec.generate_private_key(ec.SECP256R1())
    print("VAPID_CLE_PRIVEE=" + _b64(nouvelle.private_numbers().private_value.to_bytes(32, "big")))
    sys.exit(0)
