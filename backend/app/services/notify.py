"""Notifications to the user: always in the app (unless turned off), and by email when the user allows it and an
email provider (Resend or SMTP) is configured.

Only the account holder is ever emailed. Every email attempt is stored with its delivery status and error, so a
failed send is visible instead of silent.
"""
import logging
import smtplib
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Notification, User, UserPreference
from app.models.enums import NotificationChannel
from app.services import integrations

log = logging.getLogger(__name__)
RESEND_URL = "https://api.resend.com/emails"


def email_provider() -> str | None:
    s = get_settings()
    if not s.smtp_from:
        return None
    if s.resend_api_key and s.resend_api_key.get_secret_value():
        return "resend"
    if s.smtp_host:
        return "smtp"
    return None


def send_email(to: str, subject: str, text: str) -> str | None:
    """Returns None on success, or the error to store."""
    s = get_settings()
    provider = email_provider()
    if provider is None:
        return "No email provider is configured"
    try:
        if provider == "resend":
            res = httpx.post(RESEND_URL, timeout=20.0,
                             headers={"Authorization": f"Bearer {s.resend_api_key.get_secret_value()}"},
                             json={"from": s.smtp_from, "to": [to], "subject": subject, "text": text})
            if res.status_code >= 300:
                return f"Resend returned HTTP {res.status_code}"
            return None
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
        msg.set_content(text)
        cls = smtplib.SMTP_SSL if s.smtp_port == 465 else smtplib.SMTP
        with cls(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            if cls is smtplib.SMTP:
                smtp.starttls()
            if s.smtp_username and s.smtp_password:
                smtp.login(s.smtp_username, s.smtp_password.get_secret_value())
            smtp.send_message(msg)
        return None
    except (httpx.HTTPError, smtplib.SMTPException, OSError) as exc:
        log.warning("email send failed: %s", type(exc).__name__)
        return f"{type(exc).__name__}: could not send"


def prefs(db: Session, user: User) -> UserPreference:
    p = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if p is None:
        p = UserPreference(user_id=user.id)
        db.add(p)
        db.flush()
    return p


def already_sent(db: Session, user_id, dedupe_key: str) -> bool:
    return db.scalar(select(Notification.id).where(Notification.user_id == user_id,
                                                   Notification.dedupe_key == dedupe_key).limit(1)) is not None


def notify(db: Session, user: User, type_: str, title: str, body: str | None = None, link: str | None = None,
           dedupe_key: str | None = None, email: bool = True) -> list[Notification]:
    """Create the in-app notification and, if allowed and configured, email it. Skips duplicates by dedupe_key."""
    if dedupe_key and already_sent(db, user.id, dedupe_key):
        return []
    p = prefs(db, user)
    out = []
    if p.notify_in_app:
        out.append(Notification(user_id=user.id, type=type_, title=title[:300], body=body, link=link,
                                channel=NotificationChannel.in_app, delivery_status="delivered", dedupe_key=dedupe_key))
    if email and p.notify_email and email_provider() and not integrations.blocked(db, "email"):
        base = get_settings().frontend_url.rstrip("/")
        text = "\n\n".join(x for x in [body, f"Open in GreenHire: {base}{link}" if link and base else None,
                                       "You get this email because email alerts are on in your GreenHire settings."] if x)
        err = send_email(user.email, f"GreenHire: {title}"[:200], text)
        out.append(Notification(user_id=user.id, type=type_, title=title[:300], body=body, link=link,
                                channel=NotificationChannel.email, delivery_status="failed" if err else "delivered",
                                delivery_error=err, dedupe_key=dedupe_key))
    elif dedupe_key and not out:
        # Nothing to show, but remember it was handled so it is not retried every hour
        out.append(Notification(user_id=user.id, type=type_, title=title[:300], body=body, link=link,
                                channel=NotificationChannel.in_app, delivery_status="suppressed", dedupe_key=dedupe_key))
    for n in out:
        db.add(n)
    db.flush()
    return out
