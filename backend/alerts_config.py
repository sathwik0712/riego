"""Centralized limits and plain-language templates for the alert engine.

All thresholds are imported from existing modules so they stay in sync.
All farmer-facing sentences are kept in ALERT_SENTENCES for future translation.
"""

from typing import Dict

from ml.predict import MAX_READING_AGE_MINUTES
from ml.scheduler import HEAVY_RAIN_MM  # noqa: F401 - re-exported for alert rules

# Reading age limit in hours (matches ML model staleness cutoff: 360 min = 6 h)
STALE_READING_HOURS: int = MAX_READING_AGE_MINUTES // 60

# How many minutes before a scheduled session to raise a session_due alert
SESSION_DUE_MINUTES: int = 15

# Over-watering rule thresholds (24-hour window)
OVER_WATER_MINUTES_24H: int = 120
OVER_WATER_SESSIONS_24H: int = 3
OVER_WATER_RAIN_MM_24H: float = 5.0

# Drought-risk early warning thresholds
DROUGHT_RISK_GAP_PERCENT: float = 10.0
DROUGHT_RISK_DROP_PERCENT: float = 3.0
DROUGHT_RISK_TREND_HOURS: int = 6
DROUGHT_RISK_MIN_SPAN_HOURS: float = 2.0

# Fast2SMS daily caps (last 24 hours, counting ok=True sends only)
SMS_DAILY_CAP_PER_FARMER: int = 3
SMS_DAILY_CAP_TOTAL: int = 10

# Brevo supervisor email daily cap per recipient address (last 24 hours, ok=True only)
EMAIL_DAILY_CAP_PER_ADDRESS: int = 20

# Plain-language alert templates (<= 15 words each, whole numbers, no technical jargon)
ALERT_SENTENCES: Dict[str, Dict[str, str]] = {
    "very_dry": {
        "message": "Soil moisture is {moisture}% and needs at least {dry_limit}%.",
        "action": "Water this field soon so the crop stays healthy.",
    },
    "sensor_offline_stale": {
        "message": "No update from the field sensor for {time_ago}.",
        "action": "Check the sensor and add a soil reading yourself.",
    },
    "sensor_offline_never": {
        "message": "The field sensor has not sent any update yet.",
        "action": "Check the sensor and add a soil reading yourself.",
    },
    "heavy_rain_with_day": {
        "message": "{rain_mm} mm of rain is expected {day}.",
        "action": "Heavy rain is expected in the next 2 days.",
    },
    "heavy_rain_no_day": {
        "message": "{rain_mm} mm of rain is expected soon.",
        "action": "Heavy rain is expected in the next 2 days.",
    },
    "session_due": {
        "message": "Watering is due soon for {field_name}.",
        "action": "Start at {time} and water for {minutes} minutes.",
    },
    "over_watering_wet": {
        "message": "Too much water on {field_name}: soil moisture is {moisture}% (above {upper_limit}%).",
        "action": "Skip the next watering and let the soil drain.",
    },
    "over_watering_too_much": {
        "message": "Too much watering on {field_name}: {minutes_24h} minutes in {sessions_24h} sessions in the last 24 hours.",
        "action": "Skip the next watering and let the soil drain.",
    },
    "drought_risk": {
        "message": "Drought risk on {field_name}: soil moisture is {moisture}% and falling toward {dry_limit}.",
        "action_with_duration": "Plan to water for about {duration_minutes} minutes soon.",
        "action_no_duration": "Plan to water soon.",
    },
}
