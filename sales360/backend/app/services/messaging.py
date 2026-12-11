"""Email provider integration interface.

`console` (development mode) NEVER claims delivery: results are `not_sent` with an
explanation, and the message content is written to the server log for inspection.
`smtp` hands the message to a real SMTP server; status `sent` means the SMTP server
accepted it (it does not guarantee inbox delivery).
"""
import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("sales360.messaging")


@dataclass
class DeliveryResult:
    status: str          # sent | failed | not_sent
    detail: str


class EmailProvider:
    name = "base"

    def send(self, to: str, subject: str, body: str) -> DeliveryResult:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleEmailProvider(EmailProvider):
    name = "console"

    def send(self, to: str, subject: str, body: str) -> DeliveryResult:
        logger.info("[DEV EMAIL - NOT SENT] to=%s subject=%s\n%s", to, subject, body)
        return DeliveryResult("not_sent", "Development mode: no email provider configured. Message logged only.")


class SMTPEmailProvider(EmailProvider):
    name = "smtp"

    def send(self, to: str, subject: str, body: str) -> DeliveryResult:
        msg = EmailMessage()
        msg["From"] = settings.EMAIL_FROM
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
                if settings.SMTP_USE_TLS:
                    smtp.starttls()
                if settings.SMTP_USERNAME:
                    smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                refused = smtp.send_message(msg)
            if refused:
                return DeliveryResult("failed", f"Recipient refused: {', '.join(refused)}")
            return DeliveryResult("sent", "Accepted by SMTP server")
        except (smtplib.SMTPException, OSError) as exc:
            logger.warning("SMTP send failed: %s", exc)
            return DeliveryResult("failed", f"SMTP error: {exc.__class__.__name__}")


def get_email_provider() -> EmailProvider:
    if settings.EMAIL_PROVIDER == "smtp" and settings.SMTP_HOST:
        return SMTPEmailProvider()
    return ConsoleEmailProvider()


def provider_status() -> dict:
    p = get_email_provider()
    return {"email_provider": p.name, "email_live": p.name != "console",
            "payment_provider": settings.PAYMENT_PROVIDER, "payment_live": settings.PAYMENT_PROVIDER != "none"}
