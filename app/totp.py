"""Double authentification (TOTP, RFC 6238) : codes à 6 chiffres des applications d'authentification
(Google Authenticator, Microsoft Authenticator, 1Password...), et codes de secours à usage unique."""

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
PERIODE = 30  # secondes de validité d'un code
ALPHABET_SECOURS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sans 0/O, 1/I/L : pas de confusion à la lecture


def nouveau_secret() -> str:
    return pyotp.random_base32()


def uri_configuration(secret: str, email: str) -> str:
    """Adresse « otpauth:// » que l'application d'authentification lit dans le QR code."""
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=EMETTEUR)


def qr_code(texte: str) -> str:
    """QR code en SVG, renvoyé comme image « data: » (autorisée par la CSP, aucune bibliothèque d'images)."""
    tampon = io.BytesIO()
    qrcode.make(texte, image_factory=qrcode.image.svg.SvgPathImage).save(tampon)
    return "data:image/svg+xml;base64," + base64.b64encode(tampon.getvalue()).decode()


def verifier_code(secret: str, code: str, dernier_pas: int | None, maintenant: float | None = None) -> int | None:
    """Renvoie le pas de temps du code s'il est valide, sinon None.

    Tolère un décalage d'horloge de ±30 s. Un code déjà utilisé (pas <= dernier_pas) est refusé : un code intercepté
    ne peut pas être rejoué.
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
    """Les codes de secours sont aléatoires (40 bits) : une empreinte SHA-256 suffit pour ne jamais les stocker en clair."""
    return hashlib.sha256(_normaliser(code).encode()).hexdigest()


def nouveaux_codes_de_secours(nombre: int = 10) -> list[str]:
    return ["-".join("".join(secrets.choice(ALPHABET_SECOURS) for _ in range(4)) for _ in range(2))
            for _ in range(nombre)]


def consommer_code_de_secours(empreintes: list[str] | None, code: str) -> list[str] | None:
    """Si le code de secours est valide, renvoie la liste des empreintes SANS lui (usage unique), sinon None."""
    if not empreintes or len(_normaliser(code)) != 8:
        return None
    cible = empreinte(code)
    for e in empreintes:
        if hmac.compare_digest(e, cible):
            return [x for x in empreintes if x != e]
    return None
