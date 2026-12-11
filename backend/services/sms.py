"""SMS alert sender via Fast2SMS Quick SMS.

Never prints, logs, or returns FAST2SMS_API_KEY or full phone numbers.
Never raises out of send_sms or send_alert_sms_to_farmer.
"""

import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from dotenv import load_dotenv
from sqlalchemy.orm import Session

import models
from alerts_config import SMS_DAILY_CAP_PER_FARMER, SMS_DAILY_CAP_TOTAL

FAST2SMS_URL = "https://www.fast2sms.com/dev/bulkV2"
FAST2SMS_ROUTE = "q"
SMS_TIMEOUT_SECONDS = 10.0

MAX_SMS_LENGTH = 70
MAX_FIELD_NAME_LENGTH = 12

SMS_ALERT_TYPES = frozenset({"very_dry", "sensor_offline", "over_watering"})

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

FIELD_FALLBACK: Dict[str, str] = {
    "en": "Your field",
    "hi": "आपका खेत",
    "kn": "ನಿಮ್ಮ ಹೊಲ",
}

SMS_TEMPLATES: Dict[str, Dict[str, str]] = {
    "very_dry": {
        "en": "Riego: {field} is dry ({moisture}%). Water soon.",
        "hi": "Riego: {field} सूखा है ({moisture}%)। जल्दी पानी दें।",
        "kn": "Riego: {field} ಒಣಗಿದೆ ({moisture}%). ಬೇಗ ನೀರು ಕೊಡಿ.",
    },
    "sensor_offline": {
        "en": "Riego: {field} sensor offline. Check field.",
        "hi": "Riego: {field} सेंसर बंद है। खेत जाँचें।",
        "kn": "Riego: {field} ಸೆನ್ಸರ್ ಬಂದ್. ಹೊಲ ನೋಡಿ.",
    },
    "over_watering": {
        "en": "Riego: {field} has too much water. Skip watering.",
        "hi": "Riego: {field} में ज़्यादा पानी है। सिंचाई रोकें।",
        "kn": "Riego: {field} ಹೆಚ್ಚು ನೀರಿದೆ. ನೀರು ನಿಲ್ಲಿಸಿ.",
    },
}


def _get_api_key() -> Optional[str]:
    """Return FAST2SMS_API_KEY if configured, else None."""
    load_dotenv(dotenv_path=ENV_PATH)
    key = (os.getenv("FAST2SMS_API_KEY") or "").strip()
    return key if key else None


def normalize_phone(phone: Optional[str]) -> Optional[str]:
    """Normalize an Indian phone number to 10 ASCII digits, or None if invalid."""
    if not phone or not isinstance(phone, str):
        return None
    cleaned = re.sub(r"[\s\-()]+", "", phone.strip())
    if cleaned.startswith("+91"):
        cleaned = cleaned[3:]
    elif cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]
    cleaned = cleaned.lstrip("0")
    if re.fullmatch(r"\d{10}", cleaned):
        return cleaned
    return None


def _mask_last4(phone: Optional[str]) -> str:
    digits = re.sub(r"\D", "", phone or "")
    return digits[-4:] if len(digits) >= 4 else "????"


def build_sms_text(
    alert_type: str,
    field_name: Optional[str],
    language: str,
    params: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Build a short (<= 70 char) SMS message starting with 'Riego'."""
    tmpl_group = SMS_TEMPLATES.get(alert_type)
    if tmpl_group is None:
        return None

    lang = language if language in ("en", "hi", "kn") else "en"
    raw_field = field_name.strip() if isinstance(field_name, str) and field_name.strip() else ""
    short_field = raw_field[:MAX_FIELD_NAME_LENGTH] if raw_field else FIELD_FALLBACK[lang]

    moisture = ""
    if isinstance(params, dict) and params.get("moisture") is not None:
        try:
            moisture = str(int(round(float(params["moisture"]))))
        except (TypeError, ValueError):
            moisture = ""

    template = tmpl_group.get(lang) or tmpl_group["en"]
    text = template.format(field=short_field, moisture=moisture)
    if len(text) > MAX_SMS_LENGTH:
        text = text[:MAX_SMS_LENGTH]
    return text


def _extract_error_reason(resp: httpx.Response, api_key: str) -> str:
    """Return a short (<= 150 char) reason from Fast2SMS JSON 'message', or 'non-JSON response'."""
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


def send_sms(phone: str, text: str) -> bool:
    """Send one SMS via Fast2SMS Quick SMS. Never raises; logs only masked last 4 digits."""
    clean_phone = normalize_phone(phone)
    if clean_phone is None:
        print(f"[sms] skipped invalid phone ending in {_mask_last4(phone)}")
        return False

    api_key = _get_api_key()
    if not api_key:
        return False

    last4 = clean_phone[-4:]
    try:
        with httpx.Client(timeout=SMS_TIMEOUT_SECONDS) as client:
            resp = client.post(
                FAST2SMS_URL,
                headers={"authorization": api_key},
                data={
                    "route": FAST2SMS_ROUTE,
                    "message": text,
                    "numbers": clean_phone,
                },
            )
        if resp.status_code != 200:
            reason = _extract_error_reason(resp, api_key)
            print(f"[sms] send failed for ***{last4} (status={resp.status_code}, reason={reason})")
            return False
        try:
            payload = resp.json()
        except Exception:
            print(f"[sms] send failed for ***{last4} (status={resp.status_code}, reason=non-JSON response)")
            return False
        if isinstance(payload, dict) and payload.get("return") is True:
            return True
        reason = _extract_error_reason(resp, api_key)
        print(f"[sms] send rejected for ***{last4} (status={resp.status_code}, reason={reason})")
        return False
    except Exception as exc:
        print(f"[sms] send error for ***{last4} ({exc.__class__.__name__})")
        return False


def _resolve_farmer_language(db: Session, farmer: models.Farmer) -> str:
    """Use the same language source as push (PushSubscription.language), falling back to Farmer.preferred_language."""
    sub = (
        db.query(models.PushSubscription)
        .filter(models.PushSubscription.farmer_id == farmer.farmer_id)
        .order_by(models.PushSubscription.created_at.desc())
        .first()
    )
    if sub and sub.language in ("en", "hi", "kn"):
        return sub.language
    if farmer.preferred_language in ("en", "hi", "kn"):
        return farmer.preferred_language
    return "en"


def send_alert_sms_to_farmer(
    db: Session,
    farmer_id: str,
    alert_type: str,
    field_name: Optional[str] = None,
    alert_id: Optional[int] = None,
    params: Optional[Dict[str, Any]] = None,
    now_utc: Optional[datetime] = None,
) -> bool:
    """Send an SMS alert if enabled, eligible, and within 24h caps. Logs to sms_log. Never raises."""
    try:
        if alert_type not in SMS_ALERT_TYPES:
            return False

        if not _get_api_key():
            return False

        farmer = (
            db.query(models.Farmer)
            .filter(models.Farmer.farmer_id == farmer_id)
            .first()
        )
        if farmer is None or not getattr(farmer, "sms_enabled", False):
            return False

        clean_phone = normalize_phone(farmer.phone)
        if clean_phone is None:
            return False

        ref_now = now_utc or datetime.now(timezone.utc)
        cutoff_24h = ref_now - timedelta(hours=24)

        total_ok = (
            db.query(models.SmsLog)
            .filter(
                models.SmsLog.sent_at >= cutoff_24h,
                models.SmsLog.ok.is_(True),
            )
            .count()
        )
        if total_ok >= SMS_DAILY_CAP_TOTAL:
            return False

        farmer_ok = (
            db.query(models.SmsLog)
            .filter(
                models.SmsLog.farmer_id == farmer_id,
                models.SmsLog.sent_at >= cutoff_24h,
                models.SmsLog.ok.is_(True),
            )
            .count()
        )
        if farmer_ok >= SMS_DAILY_CAP_PER_FARMER:
            return False

        lang = _resolve_farmer_language(db, farmer)
        text = build_sms_text(
            alert_type=alert_type,
            field_name=field_name,
            language=lang,
            params=params,
        )
        if not text:
            return False

        ok = send_sms(clean_phone, text)

        db.add(
            models.SmsLog(
                farmer_id=farmer_id,
                alert_id=alert_id,
                sent_at=ref_now,
                ok=ok,
            )
        )
        db.commit()
        return ok
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        print(f"[sms] alert dispatch error ({exc.__class__.__name__})")
        return False
