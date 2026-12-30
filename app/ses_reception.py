"""Receiving e-mails through Amazon SES (step 16.5h).
Study: docs/mailbox_study.md; setup at AWS: docs/mailbox_ses.md.

The path of an e-mail: SES receives it (MX of the doctors' subdomain), checks the sender and viruses, stores it in an S3
bucket then WARNS MedScribe with an SNS notification signed by AWS. Here:
- `verifier_sns`: the notification is trusted only if the signature is good with AWS's certificate (downloaded only from
  `sns.<region>.amazonaws.com`, over HTTPS), if it comes from OUR topic (a topic of another AWS customer is signed too:
  without this check, anyone could write to us) and if it is recent;
- `lire_notification`: accepts only OUR bucket and an object name without surprises; nothing but these two names and AWS's
  verdicts is taken from the notification;
- `lire_objet` / `effacer_objet`: the e-mail is re-read from S3 (never trusted from the notification), AWS v4 signed request
  (`app/ses.py`), bounded size; erased at AWS as soon as it is with us;
- `courriel_depuis_mime`: the raw e-mail becomes a `CourrielEntrant`, which `courriels.recevoir` checks as for any provider
  (HTML never kept, attachments checked on their content...).
No e-mail content in the logs or in error messages (only a kind of error)."""

import base64
import binascii
import contextlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email import message_from_bytes, policy
from email.message import Message
from urllib.parse import quote, urlsplit

import httpx
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app import ses
from app.config import get_settings
from app.courriels import CourrielEntrant, PieceEntrante, Verdicts

log = logging.getLogger("medscribe.ses_reception")

DELAI = 15  # seconds, for each call to AWS
AGE_MAX_S = 2 * 24 * 3600  # an older notification is refused (AWS retries for a few hours at most)
CHAMPS_SIGNES = {
    "Notification": ("Message", "MessageId", "Subject", "Timestamp", "TopicArn", "Type"),
    "SubscriptionConfirmation": ("Message", "MessageId", "SubscribeURL", "Timestamp", "Token", "TopicArn", "Type"),
    "UnsubscribeConfirmation": ("Message", "MessageId", "SubscribeURL", "Timestamp", "Token", "TopicArn", "Type"),
}
ALGORITHMES = {"1": hashes.SHA1, "2": hashes.SHA256}  # SHA-1: the old version of SNS, still the default value
CHEMIN_CERTIFICAT = re.compile(r"/[A-Za-z0-9_.-]{1,200}\.pem")
CLE_OBJET = re.compile(r"[A-Za-z0-9_./=+-]{1,1024}")
VERDICTS = ("PASS", "FAIL", "GRAY", "PROCESSING_FAILED")
_certificats: dict[str, x509.Certificate] = {}  # address → certificate already checked (helps stay under 1 s per message)


class SnsInvalide(Exception):
    """Notification not signed by AWS for our topic (or unreadable): refused, without fetching anything."""


class NotificationRefusee(ValueError):
    """Signed notification that does not mention OUR bucket or an allowed object name."""


class AwsIndisponible(Exception):
    """S3 or SNS unreachable or in error: AWS must retry later (the message contains no data)."""


class ObjetAbsent(Exception):
    """The e-mail is no longer in the bucket (already handled then erased)."""


class ObjetTropGros(Exception):
    """The e-mail exceeds `COURRIEL_MAX_MB`: refused, never read whole."""


@dataclass
class NotificationRecue:
    message_id: str
    cle: str
    destinataires: list[str]
    source: str
    verdicts: dict[str, str] = field(default_factory=dict)
    dmarc_politique: str | None = None
    recu_le: datetime | None = None


def _client() -> httpx.Client:  # replaced in the tests (fake AWS)
    return httpx.Client(timeout=DELAI, follow_redirects=False)


# ---------- Notification SNS : adresses et signature ----------

def _adresse_sns(url: str, chemin: re.Pattern | None = None) -> bool:
    """True for an HTTPS address of `sns.<region>.amazonaws.com` (without credentials or a separate port); `chemin` =
    required shape of the path. Nothing else is ever downloaded."""
    try:
        morceaux = urlsplit(url)
        port = morceaux.port
    except ValueError:
        return False
    return (morceaux.scheme == "https" and morceaux.hostname == f"sns.{get_settings().ses_region}.amazonaws.com"
            and port in (None, 443) and "@" not in morceaux.netloc
            and (chemin is None or chemin.fullmatch(morceaux.path) is not None))


def _certificat(url: str) -> x509.Certificate:
    if url in _certificats:
        return _certificats[url]
    if not _adresse_sns(url, CHEMIN_CERTIFICAT):
        raise SnsInvalide("adresse du certificat")
    try:
        with _client() as client:
            r = client.get(url)
        if r.status_code != 200:
            raise SnsInvalide("certificat introuvable")
        cert = x509.load_pem_x509_certificate(r.content)
    except httpx.HTTPError:
        raise SnsInvalide("certificat injoignable") from None
    except ValueError:
        raise SnsInvalide("certificat illisible") from None
    if cert.not_valid_after_utc < datetime.now(UTC) or cert.not_valid_before_utc > datetime.now(UTC):
        raise SnsInvalide("certificat hors validité")
    if not isinstance(cert.public_key(), rsa.RSAPublicKey):
        raise SnsInvalide("certificat pas RSA")
    if len(_certificats) >= 8:
        _certificats.clear()
    _certificats[url] = cert
    return cert


def verifier_sns(message: dict) -> None:
    """Raises SnsInvalide if `message` (the JSON received from SNS) is not signed by AWS for OUR topic, recently."""
    champs = CHAMPS_SIGNES.get(message.get("Type"))
    algorithme = ALGORITHMES.get(message.get("SignatureVersion"))
    if champs is None or algorithme is None:
        raise SnsInvalide("type ou version")
    morceaux = []
    for champ in champs:
        valeur = message.get(champ)
        if valeur is None and champ == "Subject":
            continue  # seul champ facultatif
        if not isinstance(valeur, str):
            raise SnsInvalide("champ manquant")
        morceaux.append(f"{champ}\n{valeur}\n")
    try:
        signature = base64.b64decode(message.get("Signature") or "", validate=True)
        url_certificat = message.get("SigningCertURL")
        if not isinstance(url_certificat, str):
            raise SnsInvalide("adresse du certificat")
        _certificat(url_certificat).public_key().verify(signature, "".join(morceaux).encode(), padding.PKCS1v15(),
                                                        algorithme())
    except (binascii.Error, InvalidSignature):
        raise SnsInvalide("signature") from None
    if message["TopicArn"] != get_settings().ses_sns_rubrique:
        raise SnsInvalide("rubrique")
    try:
        quand = datetime.strptime(message["Timestamp"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    except ValueError:
        raise SnsInvalide("date") from None
    if abs(time.time() - quand.timestamp()) > AGE_MAX_S:
        raise SnsInvalide("trop ancienne")


def confirmer_abonnement(message: dict) -> None:
    """After `verifier_sns`: confirms the subscription of our entry point to our topic (AWS asks for it once)."""
    url = message.get("SubscribeURL")
    if not isinstance(url, str) or not _adresse_sns(url):
        raise SnsInvalide("adresse de confirmation")
    try:
        with _client() as client:
            r = client.get(url)
    except httpx.HTTPError:
        raise AwsIndisponible("confirmation injoignable") from None
    if r.status_code != 200:
        raise AwsIndisponible(f"confirmation refusée (HTTP {r.status_code})")


# ---------- SES notification: where the e-mail is ----------

def _verdict(recu: dict, nom: str) -> str:
    v = recu.get(nom)
    statut = v.get("status") if isinstance(v, dict) else None
    return statut if statut in VERDICTS else "GRAY"


def lire_notification(texte: str) -> NotificationRecue | None:
    """The content (JSON) of an SNS notification from SES. None if it does not concern a received e-mail (ignored);
    NotificationRefusee if it mentions another bucket or a suspicious object name."""
    try:
        contenu = json.loads(texte)
    except ValueError:
        return None
    if not isinstance(contenu, dict) or contenu.get("notificationType") != "Received":
        return None
    recu, courrier = contenu.get("receipt"), contenu.get("mail")
    action = recu.get("action") if isinstance(recu, dict) else None
    if not isinstance(courrier, dict) or not isinstance(action, dict) or action.get("type") != "S3":
        raise NotificationRefusee("action")
    s = get_settings()
    cle = action.get("objectKey")
    if action.get("bucketName") != s.ses_seau:
        raise NotificationRefusee("seau")
    if (not isinstance(cle, str) or not CLE_OBJET.fullmatch(cle) or ".." in cle or cle.startswith("/")
            or not cle.startswith(s.ses_prefixe)):
        raise NotificationRefusee("objet")
    destinataires = recu.get("recipients")
    message_id = courrier.get("messageId")
    if (not isinstance(message_id, str) or not message_id or not isinstance(destinataires, list)
            or not all(isinstance(d, str) for d in destinataires)):
        raise NotificationRefusee("champs")
    recu_le = None
    with contextlib.suppress(ValueError):
        recu_le = datetime.fromisoformat(str(recu.get("timestamp")))
    politique = recu.get("dmarcPolicy")
    source = courrier.get("source")
    return NotificationRecue(
        message_id=message_id[:1000], cle=cle, destinataires=[d for d in destinataires if d][:50],
        source=source if isinstance(source, str) else "",
        verdicts={nom: _verdict(recu, f"{nom}Verdict") for nom in ("spf", "dkim", "dmarc", "spam", "virus")},
        dmarc_politique=politique if politique in ("none", "quarantine", "reject") else None, recu_le=recu_le)


# ---------- S3 : lire puis effacer ----------

def _demande_s3(methode: str, cle: str):
    s = get_settings()
    url = f"https://{s.ses_seau}.s3.{s.ses_region}.amazonaws.com/{quote(cle, safe='/-_.~')}"
    # S3 requires the fingerprint of the content among the signed headers (here: a request without content).
    entetes = ses.signer(methode, url, {"x-amz-content-sha256": ses.VIDE}, b"", s.ses_access_key_id or "",
                         s.ses_secret_access_key or "", s.ses_region, "s3")
    entetes.pop("host")  # httpx sets it itself
    return url, entetes


def lire_objet(cle: str) -> bytes:
    """Raw content of the e-mail in the bucket. ObjetAbsent, ObjetTropGros or AwsIndisponible."""
    limite = get_settings().courriel_max_mb * 1024 * 1024
    url, entetes = _demande_s3("GET", cle)
    corps = bytearray()
    try:
        with _client() as client, client.stream("GET", url, headers=entetes) as r:
            if r.status_code in (403, 404):  # without the right to list, S3 answers 403 for a missing object
                raise ObjetAbsent
            if r.status_code != 200:
                raise AwsIndisponible(f"S3 a refusé la lecture (HTTP {r.status_code})")
            if int(r.headers.get("content-length") or 0) > limite:
                raise ObjetTropGros
            for morceau in r.iter_bytes():
                corps += morceau
                if len(corps) > limite:
                    raise ObjetTropGros
    except httpx.HTTPError as e:
        raise AwsIndisponible(f"S3 injoignable ({type(e).__name__})") from None
    return bytes(corps)


def effacer_objet(cle: str) -> bool:
    """Erases the e-mail at AWS. Never raises: the e-mail is already with us, a failure is logged and will be caught up by
    the next notification of the same message (duplicate) or by the bucket's expiry rule (docs/mailbox_ses.md)."""
    url, entetes = _demande_s3("DELETE", cle)
    try:
        with _client() as client:
            r = client.delete(url, headers=entetes)
    except httpx.HTTPError as e:
        log.warning("Effacement d'un e-mail chez AWS impossible (%s).", type(e).__name__)
        return False
    if r.status_code not in (200, 204):
        log.warning("Effacement d'un e-mail chez AWS refusé (HTTP %s).", r.status_code)
        return False
    return True


# ---------- E-mail brut → format commun ----------

def _texte(partie: Message | None) -> str | None:
    if partie is None:
        return None
    octets = partie.get_payload(decode=True)
    if octets is None:
        return None
    try:
        return octets.decode(partie.get_content_charset() or "utf-8", "replace")
    except LookupError:  # unknown character set: the text stays readable, at worst with "�"
        return octets.decode("utf-8", "replace")


def _en_tete(message: Message, nom: str) -> str:
    try:
        return str(message.get(nom) or "")
    except Exception:
        return ""


def _adresse(message: Message, nom: str) -> tuple[str, str | None]:
    """(address, display name) of the first entry of an address header; ("", None) if there is none."""
    try:
        valeur = message.get(nom)
        premiere = valeur.addresses[0] if valeur is not None and valeur.addresses else None
        return (premiere.addr_spec, premiere.display_name or None) if premiere is not None else ("", None)
    except Exception:
        return "", None


def courriel_depuis_mime(notification: NotificationRecue, brut: bytes) -> CourrielEntrant | None:
    """The raw e-mail from S3 in the common format; None if it has no readable sender (neither "From:" nor AWS source)."""
    try:
        message = message_from_bytes(brut, policy=policy.default)
    except Exception:
        return None
    expediteur, nom = _adresse(message, "From")
    if not expediteur:
        expediteur = notification.source.strip().strip("<>")
    if not expediteur:
        return None
    try:
        simple, html = message.get_body(("plain",)), message.get_body(("html",))
        parties = list(message.walk())
    except Exception:
        simple = html = None
        parties = []
    pieces: list[PieceEntrante] = []
    for partie in parties:
        if partie.is_multipart() or partie is simple or partie is html:
            continue
        nom_fichier = partie.get_filename()
        if partie.get_content_maintype() == "text" and not nom_fichier:
            continue  # variant of the text, not an attachment
        octets = partie.get_payload(decode=True)
        if octets and len(pieces) < 100:
            pieces.append(PieceEntrante(nom=(nom_fichier or "")[:1000], type_mime=partie.get_content_type()[:200],
                                        contenu_base64=base64.b64encode(octets).decode()))
    return CourrielEntrant(
        message_id=notification.message_id, destinataires=notification.destinataires or ["?"],
        expediteur=expediteur[:1000], expediteur_nom=nom[:1000] if nom else None,
        repondre_a=_adresse(message, "Reply-To")[0] or None, sujet=_en_tete(message, "Subject")[:10_000],
        texte=_texte(simple), html=_texte(html), recu_le=notification.recu_le,
        verdicts=Verdicts.model_validate(notification.verdicts), dmarc_politique=notification.dmarc_politique,
        pieces_jointes=pieces)
