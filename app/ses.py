"""Sending an e-mail through the Amazon SES v2 API (step 16.5e1). In Tel Aviv (`il-central-1`), SES offers no SMTP: only its
API (study 16.5a). No AWS library (boto3 weighs ~80 MB): an HTTPS request signed with "AWS Signature Version 4", written
here and checked by the tests against AWS's official examples.

The access keys never leave this module: neither in a log nor in an error message (only the HTTP status is logged, never
the response body, which may repeat the recipient's address)."""

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime
from urllib.parse import parse_qsl, quote, urlsplit

import httpx

from app.config import get_settings

ALGORITHME = "AWS4-HMAC-SHA256"
SERVICE = "ses"
VIDE = hashlib.sha256(b"").hexdigest()  # fingerprint of a request without content (S3 requires it as a signed header)
DELAI = 10  # seconds: beyond this, the sending is marked as failed (the doctor sees it and can send it again)


class SesErreur(Exception):
    """Sending refused or impossible; the message never contains data (status only)."""


def _hmac(cle: bytes, texte: str) -> bytes:
    return hmac.new(cle, texte.encode(), hashlib.sha256).digest()


def _encoder(texte: str) -> str:
    return quote(texte, safe="-_.~")


def signer(methode: str, url: str, entetes: dict[str, str], corps: bytes, cle_id: str, cle: str, region: str,
           service: str, quand: datetime | None = None) -> dict[str, str]:
    """Headers to send (those given + host, x-amz-date, authorization) for an AWS v4 signed request."""
    quand = (quand or datetime.now(UTC)).astimezone(UTC)
    amz_date, jour = quand.strftime("%Y%m%dT%H%M%SZ"), quand.strftime("%Y%m%d")
    morceaux = urlsplit(url)
    signes = {k.lower(): " ".join(v.split()) for k, v in entetes.items()}
    signes["host"] = morceaux.netloc
    signes["x-amz-date"] = amz_date
    noms = sorted(signes)
    requete = "\n".join([
        methode.upper(),
        "/".join(_encoder(segment) for segment in (morceaux.path or "/").split("/")),
        "&".join(f"{_encoder(k)}={_encoder(v)}"
                 for k, v in sorted(parse_qsl(morceaux.query, keep_blank_values=True))),
        "".join(f"{nom}:{signes[nom]}\n" for nom in noms),
        ";".join(noms),
        hashlib.sha256(corps).hexdigest(),
    ])
    portee = f"{jour}/{region}/{service}/aws4_request"
    a_signer = "\n".join([ALGORITHME, amz_date, portee, hashlib.sha256(requete.encode()).hexdigest()])
    cle_signature = _hmac(_hmac(_hmac(_hmac(f"AWS4{cle}".encode(), jour), region), service), "aws4_request")
    signature = hmac.new(cle_signature, a_signer.encode(), hashlib.sha256).hexdigest()
    signes["authorization"] = (f"{ALGORITHME} Credential={cle_id}/{portee}, SignedHeaders={';'.join(noms)}, "
                               f"Signature={signature}")
    return signes


def _client() -> httpx.Client:  # replaced in the tests (fake server)
    return httpx.Client(timeout=DELAI)


def envoyer(brut: bytes, expediteur: str, destinataire: str) -> str:
    """Hands the MIME message `brut` to SES; returns its id at SES. SesErreur if refused or unreachable."""
    s = get_settings()
    url = f"https://email.{s.ses_region}.amazonaws.com/v2/email/outbound-emails"
    corps = json.dumps({"FromEmailAddress": expediteur, "Destination": {"ToAddresses": [destinataire]},
                        "Content": {"Raw": {"Data": base64.b64encode(brut).decode()}}}).encode()
    entetes = signer("POST", url, {"content-type": "application/json"}, corps, s.ses_access_key_id or "",
                     s.ses_secret_access_key or "", s.ses_region, SERVICE)
    entetes.pop("host")  # httpx sets it itself (identical)
    try:
        with _client() as client:
            r = client.post(url, content=corps, headers=entetes)
    except httpx.HTTPError as e:
        raise SesErreur(f"SES injoignable ({type(e).__name__})") from None
    if r.status_code != 200:
        raise SesErreur(f"SES a refusé l'envoi (HTTP {r.status_code})")
    try:
        identifiant = r.json()["MessageId"]
    except (ValueError, KeyError, TypeError):
        raise SesErreur("Réponse de SES illisible") from None
    if not isinstance(identifiant, str) or not identifiant:
        raise SesErreur("Réponse de SES illisible")
    return identifiant[:200]
