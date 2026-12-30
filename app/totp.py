"""Two-factor authentication (TOTP, RFC 6238): 6-digit codes of authenticator apps (Google Authenticator, Microsoft
Authenticator, 1Password...), and single-use backup codes."""

import base64
import hashlib
import hmac
import io
import secrets
import time

import pyotp
import qrcode
import qrcode.image.svg

EMETTEUR = "MedScribe"
PERIODE = 30  # seconds a code is valid
ALPHABET_SECOURS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # without 0/O, 1/I/L: no confusion when reading


def nouveau_secret() -> str:
    return pyotp.random_base32()


def uri_configuration(secret: str, email: str) -> str:
    """"otpauth://" address that the authenticator app reads in the QR code."""
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=EMETTEUR)


def qr_code(texte: str) -> str:
    """QR code as SVG, returned as a "data:" image (allowed by the CSP, no image library)."""
    tampon = io.BytesIO()
    qrcode.make(texte, image_factory=qrcode.image.svg.SvgPathImage).save(tampon)
    return "data:image/svg+xml;base64," + base64.b64encode(tampon.getvalue()).decode()


def verifier_code(secret: str, code: str, dernier_pas: int | None, maintenant: float | None = None) -> int | None:
    """Returns the time step of the code if it is valid, otherwise None.

    Tolerates a clock drift of ±30 s. A code already used (step <= dernier_pas) is refused: an intercepted code cannot be
    replayed.
    """
    code = (code or "").replace(" ", "")
    if len(code) != 6 or not code.isdigit():
        return None
    totp = pyotp.TOTP(secret)
    pas_actuel = int(maintenant if maintenant is not None else time.time()) // PERIODE
    for pas in (pas_actuel - 1, pas_actuel, pas_actuel + 1):
        if dernier_pas is not None and pas <= dernier_pas:
            continue
        if hmac.compare_digest(totp.at(pas * PERIODE), code):
            return pas
    return None


def _normaliser(code: str) -> str:
    return (code or "").upper().replace("-", "").replace(" ", "")


def empreinte(code: str) -> str:
    """Backup codes are random (40 bits): a SHA-256 fingerprint is enough to never store them in clear text."""
    return hashlib.sha256(_normaliser(code).encode()).hexdigest()


def nouveaux_codes_de_secours(nombre: int = 10) -> list[str]:
    return ["-".join("".join(secrets.choice(ALPHABET_SECOURS) for _ in range(4)) for _ in range(2))
            for _ in range(nombre)]


def consommer_code_de_secours(empreintes: list[str] | None, code: str) -> list[str] | None:
    """If the backup code is valid, returns the list of fingerprints WITHOUT it (single use), otherwise None."""
    if not empreintes or len(_normaliser(code)) != 8:
        return None
    cible = empreinte(code)
    for e in empreintes:
        if hmac.compare_digest(e, cible):
            return [x for x in empreintes if x != e]
    return None
