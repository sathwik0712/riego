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
}
