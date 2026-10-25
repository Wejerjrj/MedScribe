"""Envoi d'e-mails par SMTP (Brevo, Mailjet, Amazon SES, OVH... : tous proposent SMTP).

Sans SMTP_HOST configuré, aucun e-mail ne part : on le signale dans les logs, sans jamais y écrire le contenu (un lien
de réinitialisation dans un log serait une porte d'entrée).
"""

import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger("medscribe.emails")


def envoyer(destinataire: str, sujet: str, texte: str, langue: str = "fr") -> bool:
    """Envoie un e-mail texte (`langue` : celle du texte, annoncée au logiciel de messagerie). Renvoie False si l'envoi
    est impossible (non configuré ou erreur), sans lever."""
    s = get_settings()
    if not s.smtp_host:
        log.warning("Envoi d'e-mail non configuré (SMTP_HOST vide) : message « %s » non envoyé.", sujet)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, destinataire, sujet
    msg.set_content(texte)
    # Après set_content, qui efface les en-têtes « Content-* » (vu par le test). Hébreu, arabe : le logiciel de
    # messagerie peut afficher le texte de droite à gauche.
    msg["Content-Language"] = langue
    try:
        remettre_smtp(msg)
        return True
    except (OSError, smtplib.SMTPException):
        log.exception("Échec de l'envoi de l'e-mail « %s ».", sujet)
        return False


def remettre_smtp(msg: EmailMessage, expediteur: str | None = None, destinataire: str | None = None) -> None:
    """Remet le message au serveur SMTP configuré ; lève OSError / SMTPException. `expediteur` et `destinataire`
    imposent l'enveloppe (sinon tirée des en-têtes) : la boîte du médecin (16.5e1) ne laisse rien deviner."""
    s = get_settings()
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password or "")
        smtp.send_message(msg, from_addr=expediteur, to_addrs=[destinataire] if destinataire else None)
