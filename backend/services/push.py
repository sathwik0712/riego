"""Web Push notification sender using pywebpush and VAPID keys.

Never prints, logs, or returns VAPID private keys, subscription endpoints,
encryption keys, or notification payloads. Never raises out of send_push_to_farmer.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from pywebpush import WebPushException, webpush
from sqlalchemy.orm import Session

import models

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

IST = ZoneInfo("Asia/Kolkata")

PUSH_TIMEOUT_SECONDS = 10
PUSH_TTL_SECONDS = 6 * 3600  # 6 hours
MAX_ALERT_PUSHES_PER_FARMER_PER_DAY = 20
MAX_FAILURE_COUNT = 5

# In-memory daily alert push cap per farmer (Asia/Kolkata calendar day)
_ALERT_DAILY_PUSHES: Dict[Tuple[str, str], int] = {}

FIELD_FALLBACK: Dict[str, str] = {
    "en": "Your field",
    "hi": "आपका खेत",
    "kn": "ನಿಮ್ಮ ಹೊಲ",
}

PUSH_TEMPLATES: Dict[str, Dict[str, str]] = {
    "very_dry": {
        "en": "{field}: soil is very dry. Open Riego to see what to do.",
        "hi": "{field}: मिट्टी बहुत सूखी है। क्या करना है, देखने के लिए Riego खोलें।",
        "kn": "{field}: ಮಣ್ಣು ತುಂಬಾ ಒಣಗಿದೆ. ಏನು ಮಾಡಬೇಕೆಂದು ನೋಡಲು Riego ತೆರೆಯಿರಿ.",
    },
    "sensor_offline": {
        "en": "{field}: the sensor has stopped reporting. Open Riego to check.",
        "hi": "{field}: सेंसर से अपडेट आना बंद हो गया है। जाँचने के लिए Riego खोलें।",
        "kn": "{field}: ಸೆನ್ಸರ್‌ನಿಂದ ಮಾಹಿತಿ ಬರುವುದು ನಿಂತಿದೆ. ಪರಿಶೀಲಿಸಲು Riego ತೆರೆಯಿರಿ.",
    },
    "heavy_rain": {
        "en": "{field}: heavy rain is coming. Open Riego to see the advice.",
        "hi": "{field}: तेज़ बारिश आने वाली है। सलाह देखने के लिए Riego खोलें।",
        "kn": "{field}: ಭಾರೀ ಮಳೆ ಬರಲಿದೆ. ಸಲಹೆ ನೋಡಲು Riego ತೆರೆಯಿರಿ.",
    },
    "session_due": {
        "en": "{field}: time to water soon. Open Riego to see the plan.",
        "hi": "{field}: जल्दी सिंचाई का समय है। योजना देखने के लिए Riego खोलें।",
        "kn": "{field}: ಶೀಘ್ರದಲ್ಲೇ ನೀರು ಹಾಕುವ ಸಮಯ. ಯೋಜನೆ ನೋಡಲು Riego ತೆರೆಯಿರಿ.",
    },
    "over_watering": {
        "en": "{field}: too much water. Open Riego to see what to do.",
        "hi": "{field}: खेत में ज़्यादा पानी हो गया है। क्या करना है, देखने के लिए Riego खोलें।",
        "kn": "{field}: ಹೊಲದಲ್ಲಿ ಹೆಚ್ಚು ನೀರಾಗಿದೆ. ಏನು ಮಾಡಬೇಕೆಂದು ನೋಡಲು Riego ತೆರೆಯಿರಿ.",
    },
    "drought_risk": {
        "en": "{field}: soil moisture is falling toward the dry limit. Open Riego to see the plan.",
        "hi": "{field}: मिट्टी की नमी सूखे स्तर की ओर गिर रही है। योजना देखने के लिए Riego खोलें।",
        "kn": "{field}: ಮಣ್ಣಿನ ತೇವಾಂಶ ಒಣ ಮಟ್ಟದತ್ತ ಇಳಿಯುತ್ತಿದೆ. ಯೋಜನೆ ನೋಡಲು Riego ತೆರೆಯಿರಿ.",
    },
    "default": {
        "en": "New Riego alert. Open the app.",
        "hi": "Riego में नई चेतावनी है। ऐप खोलें।",
        "kn": "Riego ನಲ್ಲಿ ಹೊಸ ಎಚ್ಚರಿಕೆ ಇದೆ. ಆಪ್ ತೆರೆಯಿರಿ.",
    },
    "test": {
        "en": "Notifications are on.",
        "hi": "सूचनाएँ चालू हैं।",
        "kn": "ಅಧಿಸೂಚನೆಗಳು ಆನ್ ಆಗಿವೆ.",
    },
}


def clear_memory() -> None:
    """Clear in-memory daily alert push counters (primarily for testing)."""
    _ALERT_DAILY_PUSHES.clear()


def _get_vapid_config() -> Optional[Tuple[str, str, str]]:
    """Return (public_key, private_key, subject) if all three are configured, else None."""
    load_dotenv(dotenv_path=ENV_PATH)
    pub = (os.getenv("VAPID_PUBLIC_KEY") or "").strip()
    priv = (os.getenv("VAPID_PRIVATE_KEY") or "").strip()
    sub = (os.getenv("VAPID_SUBJECT") or "").strip()
    if pub and priv and sub:
        return pub, priv, sub
    return None


def get_vapid_public_key() -> Optional[str]:
    """Return the VAPID public key if push is fully configured, else None."""
    cfg = _get_vapid_config()
    return cfg[0] if cfg else None


def build_push_payload(
    alert_type: str,
    field_name: Optional[str],
    alert_id: Optional[int],
    language: str,
) -> Dict[str, Any]:
    """Build the Web Push JSON payload in the subscription's language."""
    lang = language if language in ("en", "hi", "kn") else "en"
    clean_field = field_name.strip() if isinstance(field_name, str) and field_name.strip() else FIELD_FALLBACK[lang]

    tmpl_group = PUSH_TEMPLATES.get(alert_type) or PUSH_TEMPLATES["default"]
    body_template = tmpl_group.get(lang) or tmpl_group["en"]
    body = body_template.format(field=clean_field)

    tag = f"alert-{alert_id}" if alert_id is not None else f"alert-{alert_type}"
    return {
        "title": "Riego",
        "body": body,
        "tag": tag,
        "url": "/alerts",
        "alert_id": alert_id,
    }


def send_push_to_farmer(
    db: Session,
    farmer_id: str,
    alert_type: str,
    field_name: Optional[str] = None,
    alert_id: Optional[int] = None,
    count_against_daily_cap: bool = True,
) -> int:
    """Send a Web Push notification to all active subscriptions of a farmer.

    Returns the number of devices that accepted the notification.
    Never raises.
    """
    try:
        cfg = _get_vapid_config()
        if not cfg:
            return 0
        _pub_key, priv_key, subject = cfg

        day_str = datetime.now(IST).strftime("%Y-%m-%d")
        if count_against_daily_cap:
            used = _ALERT_DAILY_PUSHES.get((day_str, farmer_id), 0)
            if used >= MAX_ALERT_PUSHES_PER_FARMER_PER_DAY:
                return 0

        subs = (
            db.query(models.PushSubscription)
            .filter(models.PushSubscription.farmer_id == farmer_id)
            .all()
        )
        if not subs:
            return 0

        urgency = "high" if alert_type in ("very_dry", "heavy_rain") else "normal"
        now_utc = datetime.now(timezone.utc)
        sent = 0
        dirty = False

        for sub in subs:
            payload = build_push_payload(
                alert_type=alert_type,
                field_name=field_name,
                alert_id=alert_id,
                language=sub.language,
            )
            payload_json = json.dumps(payload, ensure_ascii=False)

            try:
                webpush(
                    subscription_info={
                        "endpoint": sub.endpoint,
                        "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                    },
                    data=payload_json,
                    vapid_private_key=priv_key,
                    vapid_claims={"sub": subject},
                    ttl=PUSH_TTL_SECONDS,
                    timeout=PUSH_TIMEOUT_SECONDS,
                    headers={"Urgency": urgency},
                )
                sub.last_success_at = now_utc
                sub.failure_count = 0
                sent += 1
                dirty = True
            except WebPushException as exc:
                status_code = getattr(getattr(exc, "response", None), "status_code", None)
                if status_code in (404, 410):
                    db.delete(sub)
                    dirty = True
                else:
                    sub.failure_count = (sub.failure_count or 0) + 1
                    if sub.failure_count >= MAX_FAILURE_COUNT:
                        db.delete(sub)
                    dirty = True
            except Exception:
                sub.failure_count = (sub.failure_count or 0) + 1
                if sub.failure_count >= MAX_FAILURE_COUNT:
                    db.delete(sub)
                dirty = True

        if dirty:
            try:
                db.commit()
            except Exception:
                try:
                    db.rollback()
                except Exception:
                    pass

        if count_against_daily_cap and sent > 0:
            _ALERT_DAILY_PUSHES[(day_str, farmer_id)] = (
                _ALERT_DAILY_PUSHES.get((day_str, farmer_id), 0) + 1
            )

        return sent
    except Exception:
        return 0
