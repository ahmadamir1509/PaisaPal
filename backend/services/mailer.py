"""Sends email through an SMTP account (Gmail by default), set up in backend/.env.

The connection is always encrypted (STARTTLS with certificate checking). Gmail needs an "app password":
the normal Google password does not work here. Nothing about the message is ever logged.
"""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from config.settings import get_settings

logger = logging.getLogger("paisapal.mail")


class MailNotConfigured(Exception):
    pass


class MailFailed(Exception):
    pass


def send_email(to: str, subject: str, text: str) -> None:
    s = get_settings()
    if not s.mail_configured:
        raise MailNotConfigured
    message = EmailMessage()
    message["From"] = f"PaisaPal <{s.smtp_user}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as server:
            server.starttls(context=ssl.create_default_context())
            # Google shows app passwords in groups of four; the spaces are not part of the password
            server.login(s.smtp_user, s.smtp_password.replace(" ", ""))
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        logger.error("The mail server refused SMTP_USER / SMTP_PASSWORD in backend/.env")
        raise MailFailed("The mail server refused the login. Check SMTP_USER and SMTP_PASSWORD (use an app password).") from exc
    except (smtplib.SMTPException, OSError) as exc:
        logger.error("Sending an email failed: %s", type(exc).__name__)
        raise MailFailed("The email could not be sent.") from exc
