"""Sending e-mails through SMTP (Brevo, Mailjet, Amazon SES, OVH...: they all offer SMTP).

Without SMTP_HOST configured, no e-mail goes out: it is reported in the logs, without ever writing the content there (a reset
link in a log would be a way in).
"""

import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger("medscribe.emails")


def envoyer(destinataire: str, sujet: str, texte: str, langue: str = "fr") -> bool:
    """Sends a text e-mail (`langue`: the text's language, announced to the mail client). Returns False if sending is
    impossible (not configured or an error), without raising."""
    s = get_settings()
    if not s.smtp_host:
        log.warning("Envoi d'e-mail non configuré (SMTP_HOST vide) : message « %s » non envoyé.", sujet)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, destinataire, sujet
    msg.set_content(texte)
    # After set_content, which erases the "Content-*" headers (seen by the test). Hebrew, Arabic: the mail client can show
    # the text from right to left.
    msg["Content-Language"] = langue
    try:
        remettre_smtp(msg)
        return True
    except (OSError, smtplib.SMTPException):
        log.exception("Échec de l'envoi de l'e-mail « %s ».", sujet)
        return False


def remettre_smtp(msg: EmailMessage, expediteur: str | None = None, destinataire: str | None = None) -> None:
    """Hands the message to the configured SMTP server; raises OSError / SMTPException. `expediteur` and `destinataire`
    set the envelope (otherwise taken from the headers): the doctor's mailbox (16.5e1) lets nothing be guessed."""
    s = get_settings()
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password or "")
        smtp.send_message(msg, from_addr=expediteur, to_addrs=[destinataire] if destinataire else None)
