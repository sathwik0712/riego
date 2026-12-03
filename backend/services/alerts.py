"""Alert engine for evaluating field conditions and syncing alert rows.

Rules:
- very_dry (critical): pumped field, fresh reading below crop dry limit, not paused.
- sensor_offline (warning): sensor field with reading older than STALE_READING_HOURS or never reported.
- heavy_rain (info): non-rain-fed field with >= HEAVY_RAIN_MM expected in next 48 hours.
"""

from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models  # noqa: E402
from alerts_config import (  # noqa: E402
    ALERT_SENTENCES,
    HEAVY_RAIN_MM,
    STALE_READING_HOURS,
)
from ml.explain_facts import get_field_facts  # noqa: E402
from ml.scheduler import is_soil_very_dry  # noqa: E402


def _format_age(hours: float) -> str:
    """Format elapsed hours as whole hours (< 48 h) or whole days (>= 48 h)."""
    h = float(hours)
    if h < 48.0:
        h_int = max(1, int(round(h)))
        return "1 hour" if h_int == 1 else f"{h_int} hours"
    days = max(1, int(round(h / 24.0)))
    return "1 day" if days == 1 else f"{days} days"


def _format_rain_day(rain_in_next_hours: Optional[int]) -> Optional[str]:
    """Convert rain_in_next_hours to 'today' or 'tomorrow', or None if unknown."""
    if rain_in_next_hours is None:
        return None
    try:
        val = int(rain_in_next_hours)
    except (TypeError, ValueError):
        return None
    if 0 <= val <= 23:
        return "today"
    if 24 <= val <= 47:
        return "tomorrow"
    return None


def evaluate_alert_rules(facts: Dict[str, Any]) -> List[Dict[str, str]]:
    """Pure function: evaluate alert rules from a get_field_facts dict.

    Returns a list of wanted alert dicts:
      [{"alert_type": ..., "severity": ..., "message": ..., "action": ...}, ...]
    Never touches the database or network.
    """
    wanted: List[Dict[str, str]] = []

    irr_type = facts.get("irrigation_type")
    is_rain_fed = irr_type == "rain-fed"
    has_sensor = (
        bool(facts["has_sensor"])
        if "has_sensor" in facts
        else irr_type == "sensor"
    )

    soil_moisture = facts.get("soil_moisture_percent")
    reading_age_hours = facts.get("reading_age_hours")
    pause_active = bool(facts.get("pause_active", False))

    is_fresh_reading = (
        soil_moisture is not None
        and reading_age_hours is not None
        and float(reading_age_hours) <= STALE_READING_HOURS
    )

    sched = facts.get("scheduler_decision")
    block_rule = sched.get("block_rule") if isinstance(sched, dict) else None
    heavy_rain_blocked = block_rule == "rain_heavy"

    # 1. very_dry (critical): pumped field, fresh reading below crop dry limit, not paused, not blocked by heavy rain
    if not is_rain_fed and is_fresh_reading and not pause_active and not heavy_rain_blocked:
        pred_input = {
            "water_source": "Pump",
            "latest_moisture_pct": soil_moisture,
            "crop": facts.get("crop"),
            "growth_stage": facts.get("crop_stage"),
        }
        if is_soil_very_dry(pred_input):
            dry_limit = facts.get("dry_limit_percent")
            if dry_limit is not None:
                tmpl = ALERT_SENTENCES["very_dry"]
                wanted.append({
                    "alert_type": "very_dry",
                    "severity": "critical",
                    "message": tmpl["message"].format(
                        moisture=int(round(float(soil_moisture))),
                        dry_limit=int(round(float(dry_limit))),
                    ),
                    "action": tmpl["action"],
                })

    # 2. sensor_offline (warning): sensor field with stale reading or never reported
    if has_sensor:
        if soil_moisture is None or reading_age_hours is None:
            tmpl = ALERT_SENTENCES["sensor_offline_never"]
            wanted.append({
                "alert_type": "sensor_offline",
                "severity": "warning",
                "message": tmpl["message"],
                "action": tmpl["action"],
            })
        elif float(reading_age_hours) > STALE_READING_HOURS:
            tmpl = ALERT_SENTENCES["sensor_offline_stale"]
            wanted.append({
                "alert_type": "sensor_offline",
                "severity": "warning",
                "message": tmpl["message"].format(
                    time_ago=_format_age(float(reading_age_hours)),
                ),
                "action": tmpl["action"],
            })

    # 3. heavy_rain (info): non-rain-fed field with >= HEAVY_RAIN_MM in next 48 hours
    rain_mm = facts.get("rain_forecast_mm")
    if not is_rain_fed and rain_mm is not None:
        try:
            rain_val = float(rain_mm)
        except (TypeError, ValueError):
            rain_val = 0.0
        if rain_val >= HEAVY_RAIN_MM:
            day = _format_rain_day(facts.get("rain_in_next_hours"))
            if day:
                tmpl = ALERT_SENTENCES["heavy_rain_with_day"]
                msg = tmpl["message"].format(
                    rain_mm=int(round(rain_val)),
                    day=day,
                )
                act = tmpl["action"]
            else:
                tmpl = ALERT_SENTENCES["heavy_rain_no_day"]
                msg = tmpl["message"].format(rain_mm=int(round(rain_val)))
                act = tmpl["action"]
            wanted.append({
                "alert_type": "heavy_rain",
                "severity": "info",
                "message": msg,
                "action": act,
            })

    return wanted


def sync_alerts_for_field(db: Session, field: models.Field) -> Dict[str, Any]:
    """Evaluate alert rules for a field (read-only) and reconcile saved Alert rows.

    - Creates a new active row for any wanted alert without an active row.
    - Leaves existing active rows untouched (no duplicates, keeps created_at).
    - Marks active rows as 'resolved' with resolved_at when no longer wanted.
    - Never calls the weather API, never writes outside alerts, rolls back on DB
      errors, and never raises to the caller.
    """
    created: List[str] = []
    resolved: List[str] = []

    try:
        facts = get_field_facts(db, field)
        wanted = evaluate_alert_rules(facts)
        wanted_by_type = {a["alert_type"]: a for a in wanted}

        now_utc = datetime.now(timezone.utc)

        active_rows = (
            db.query(models.Alert)
            .filter(
                models.Alert.field_id == field.id,
                models.Alert.status == "active",
            )
            .all()
        )

        existing_active_types = set()
        for row in active_rows:
            if row.alert_type not in wanted_by_type:
                row.status = "resolved"
                row.resolved_at = now_utc
                resolved.append(row.alert_type)
            else:
                existing_active_types.add(row.alert_type)

        for alert_type, alert_data in wanted_by_type.items():
            if alert_type not in existing_active_types:
                new_alert = models.Alert(
                    farmer_id=field.farmer_id,
                    field_id=field.id,
                    alert_type=alert_type,
                    severity=alert_data["severity"],
                    message=alert_data["message"],
                    action=alert_data["action"],
                    status="active",
                )
                db.add(new_alert)
                created.append(alert_type)

        if created or resolved:
            db.commit()

        return {"created": created, "resolved": resolved}
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        print(f"[alerts] sync_alerts_for_field failed: {exc.__class__.__name__}")
        return {"created": [], "resolved": [], "error": True}
