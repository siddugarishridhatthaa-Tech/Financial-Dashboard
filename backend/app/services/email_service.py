import logging
import smtplib
from email.message import EmailMessage

from flask import current_app, request

logger = logging.getLogger(__name__)


def is_smtp_configured() -> bool:
    return bool(current_app.config.get("SMTP_HOST", "").strip())


def send_email(to_email: str, subject: str, body_text: str) -> bool:
    host = (current_app.config.get("SMTP_HOST") or "").strip()
    if not host:
        return False

    port = int(current_app.config.get("SMTP_PORT", 587))
    user = (current_app.config.get("SMTP_USER") or "").strip()
    password = (current_app.config.get("SMTP_PASSWORD") or "").strip()
    use_tls = bool(current_app.config.get("SMTP_USE_TLS", True))
    sender = (current_app.config.get("SMTP_FROM") or user or "noreply@finpulse.app").strip()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(host, port, timeout=10) as server:
            if use_tls:
                server.starttls()
            if user and password:
                server.login(user, password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("Failed to send email to %s via %s:%s: %s", to_email, host, port, exc)
        return False


def send_password_reset_email(to_email: str, full_name: str, raw_token: str) -> bool:
    base_url = (current_app.config.get("APP_BASE_URL") or "").strip().rstrip("/")
    if not base_url:
        try:
            base_url = request.host_url.rstrip("/")
        except RuntimeError:
            base_url = "http://127.0.0.1:5000"

    reset_link = f"{base_url}/reset-password?token={raw_token}"
    body = (
        f"Hello {full_name},\n\n"
        "We received a request to reset your FinPulse AI password.\n"
        f"Open the link below within 30 minutes to set a new password:\n\n{reset_link}\n\n"
        "If you did not request this, you can safely ignore this email.\n"
    )
    return send_email(to_email, "FinPulse AI — Password Reset Request", body)
