"""Supervisor email alert sender via Brevo transactional email API.

Never prints, logs, or returns BREVO_API_KEY or full recipient email addresses.
Never raises out of send_email or send_alert_emails_for_field.
"""

import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from sqlalchemy.orm import Session

import models
from alerts_config import EMAIL_DAILY_CAP_PER_ADDRESS

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
EMAIL_TIMEOUT_SECONDS = 10.0

IST = ZoneInfo("Asia/Kolkata")

EMAIL_ALERT_TYPES = frozenset({
    "very_dry",
    "sensor_offline",
    "over_watering",
    "drought_risk",
})

ALERT_SHORT_TITLES = {
    "very_dry": "Soil very dry",
    "sensor_offline": "Sensor offline",
    "over_watering": "Over-watering",
    "drought_risk": "Drought risk",
}

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_optional_email(raw: Optional[str]) -> Tuple[Optional[str], bool]:
    """Trim and lowercase an optional email.

    Returns (clean_email, is_valid). Empty string or None returns (None, True).
    """
    if raw is None:
        return None, True
    clean = raw.strip().lower()
    if not clean:
        return None, True
    if len(clean) > 254 or not EMAIL_RE.match(clean):
        return None, False
    return clean, True


def _get_brevo_config() -> Optional[Tuple[str, str]]:
    """Return (api_key, sender_email) if both are configured, else None."""
    load_dotenv(dotenv_path=ENV_PATH)
    api_key = (os.getenv("BREVO_API_KEY") or "").strip()
    sender_email = (os.getenv("BREVO_SENDER_EMAIL") or "").strip()
    if api_key and sender_email:
        return api_key, sender_email
    return None


def mask_email(email: Optional[str]) -> str:
    """Mask email address for logs, e.g. s***@gmail.com."""
    if not email or "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    first = local[0] if local else "*"
    return f"{first}***@{domain}"


def _extract_error_reason(resp: httpx.Response, api_key: str) -> str:
    """Return a short (<= 150 char) reason from Brevo JSON 'message', or 'non-JSON response'."""
    try:
        payload = resp.json()
    except Exception:
        return "non-JSON response"

    reason = ""
    if isinstance(payload, dict):
        raw_msg = payload.get("message")
        if isinstance(raw_msg, list):
            reason = "; ".join(str(item).strip() for item in raw_msg if str(item).strip())
        elif raw_msg is not None:
            reason = str(raw_msg).strip()

    reason = " ".join(reason.split())
    if api_key:
        reason = reason.replace(api_key, "[REDACTED]")
    if len(reason) > 150:
        reason = reason[:150]
    return reason or "unknown"


def build_email_content(
    alert_type: str,
    field_name: Optional[str],
    message: str,
    action: str,
    created_at: Optional[datetime] = None,
) -> Tuple[str, str]:
    """Build English-only subject and plain-text body (no links) for supervisor email."""
    clean_field = (
        field_name.strip()
        if isinstance(field_name, str) and field_name.strip()
        else "Your field"
    )
    short_title = ALERT_SHORT_TITLES.get(alert_type, "Alert")
    subject = f"Riego alert: {clean_field} - {short_title}"

    ref_dt = created_at or datetime.now(timezone.utc)
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=timezone.utc)
    ist_str = ref_dt.astimezone(IST).strftime("%Y-%m-%d %H:%M IST")

    body = (
        f"{message}\n\n"
        f"Recommended action: {action}\n"
        f"Time: {ist_str}\n\n"
        "This is an automatic message from Riego."
    )
    return subject, body


def send_email(to_email: str, subject: str, text: str) -> bool:
    """Send one plain-text email via Brevo. Never raises; masks address in logs."""
    cfg = _get_brevo_config()
    if not cfg:
        return False
    api_key, sender_email = cfg
    masked = mask_email(to_email)

    try:
        with httpx.Client(timeout=EMAIL_TIMEOUT_SECONDS) as client:
            resp = client.post(
                BREVO_URL,
                headers={"api-key": api_key},
                json={
                    "sender": {"name": "Riego", "email": sender_email},
                    "to": [{"email": to_email}],
                    "subject": subject,
                    "textContent": text,
                },
            )
        if 200 <= resp.status_code < 300:
            return True
        reason = _extract_error_reason(resp, api_key)
        print(f"[email] send failed for {masked} (status={resp.status_code}, reason={reason})")
        return False
    except Exception as exc:
        print(f"[email] send error for {masked} ({exc.__class__.__name__})")
        return False


def send_alert_emails_for_field(
    db: Session,
    field_id: int,
    alert_type: str,
    field_name: Optional[str],
    alert_id: Optional[int],
    message: str,
    action: str,
    created_at: Optional[datetime] = None,
    now_utc: Optional[datetime] = None,
) -> int:
    """Send alert emails to all supervisors of a field (respecting 24h per-address cap). Never raises."""
    try:
        if alert_type not in EMAIL_ALERT_TYPES:
            return 0
        if not _get_brevo_config():
            return 0

        supervisors = (
            db.query(models.SupervisorEmail)
            .filter(models.SupervisorEmail.field_id == field_id)
            .order_by(models.SupervisorEmail.id.asc())
            .all()
        )

        recipients: List[str] = []
        seen = set()
        for sup in supervisors:
            addr, valid = normalize_optional_email(sup.email)
            if addr and valid and addr not in seen:
                seen.add(addr)
                recipients.append(addr)

        field_row = (
            db.query(models.Field)
            .filter(models.Field.id == field_id)
            .first()
        )
        if field_row is not None:
            owner = (
                db.query(models.Farmer)
                .filter(models.Farmer.farmer_id == field_row.farmer_id)
                .first()
            )
            if owner is not None:
                owner_addr, owner_valid = normalize_optional_email(getattr(owner, "email", None))
                if owner_addr and owner_valid and owner_addr not in seen:
                    seen.add(owner_addr)
                    recipients.append(owner_addr)

        if not recipients:
            return 0

        subject, body = build_email_content(
            alert_type=alert_type,
            field_name=field_name,
            message=message,
            action=action,
            created_at=created_at,
        )

        ref_now = now_utc or datetime.now(timezone.utc)
        cutoff_24h = ref_now - timedelta(hours=24)
        sent = 0

        for addr in recipients:
            ok_count = (
                db.query(models.EmailLog)
                .filter(
                    models.EmailLog.to_email == addr,
                    models.EmailLog.sent_at >= cutoff_24h,
                    models.EmailLog.ok.is_(True),
                )
                .count()
            )
            if ok_count >= EMAIL_DAILY_CAP_PER_ADDRESS:
                continue

            ok = send_email(addr, subject, body)
            db.add(
                models.EmailLog(
                    field_id=field_id,
                    alert_id=alert_id,
                    to_email=addr,
                    sent_at=ref_now,
                    ok=ok,
                )
            )
            db.commit()
            if ok:
                sent += 1

        return sent
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        print(f"[email] alert dispatch error ({exc.__class__.__name__})")
        return 0
