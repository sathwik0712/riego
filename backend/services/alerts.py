"""Alert engine for evaluating field conditions and syncing alert rows.

Rules:
- very_dry (critical): pumped field, fresh reading below crop dry limit, not paused.
- sensor_offline (warning): sensor field with reading older than STALE_READING_HOURS or never reported.
- heavy_rain (info): non-rain-fed field with >= HEAVY_RAIN_MM expected in next 48 hours.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import threading
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models  # noqa: E402
from database import SessionLocal  # noqa: E402
from alerts_config import (  # noqa: E402
    ALERT_SENTENCES,
    DROUGHT_RISK_DROP_PERCENT,
    DROUGHT_RISK_GAP_PERCENT,
    DROUGHT_RISK_MIN_SPAN_HOURS,
    DROUGHT_RISK_TREND_HOURS,
    HEAVY_RAIN_MM,
    OVER_WATER_MINUTES_24H,
    OVER_WATER_RAIN_MM_24H,
    OVER_WATER_SESSIONS_24H,
    SESSION_DUE_MINUTES,
    STALE_READING_HOURS,
)
from crop_targets import get_target_range  # noqa: E402
from ml.explain_facts import get_field_facts  # noqa: E402
from ml.predict import get_decision_threshold  # noqa: E402
from ml.scheduler import is_soil_very_dry, slots_from_recommendation  # noqa: E402
from services.email_alerts import send_alert_emails_for_field  # noqa: E402
from services.push import send_push_to_farmer  # noqa: E402
from services.sms import send_alert_sms_to_farmer  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")


def _to_ist(dt: Optional[datetime]) -> datetime:
    """Convert a datetime to Asia/Kolkata, defaulting to current IST time."""
    if dt is None:
        return datetime.now(IST)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def _format_clock_time(dt: datetime) -> str:
    """Format IST datetime as 12-hour clock time like '6:00 AM'."""
    hour_12 = dt.hour % 12 or 12
    ampm = "AM" if dt.hour < 12 else "PM"
    return f"{hour_12}:{dt.minute:02d} {ampm}"


def _age_parts(hours: float) -> tuple[int, str]:
    """Return (age_value, age_unit) using whole hours (< 48 h) or whole days (>= 48 h)."""
    h = float(hours)
    if h < 48.0:
        return max(1, int(round(h))), "hour"
    return max(1, int(round(h / 24.0))), "day"


def _format_age(hours: float) -> str:
    """Format elapsed hours as whole hours (< 48 h) or whole days (>= 48 h)."""
    val, unit = _age_parts(hours)
    return f"1 {unit}" if val == 1 else f"{val} {unit}s"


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


def evaluate_alert_rules(
    facts: Dict[str, Any],
    now: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """Pure function: evaluate alert rules from a get_field_facts dict.

    Returns a list of wanted alert dicts:
      [{"alert_type": ..., "severity": ..., "message": ..., "action": ..., "params": ...}, ...]
    Never touches the database or network.
    """
    wanted: List[Dict[str, Any]] = []
    now_ist = _to_ist(now)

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

    dry_limit_override = facts.get("alert_dry_limit")
    offline_hours_override = facts.get("alert_offline_hours")
    rain_mm_override = facts.get("alert_rain_mm")

    effective_offline_hours = (
        float(offline_hours_override)
        if offline_hours_override is not None
        else float(STALE_READING_HOURS)
    )
    effective_rain_mm = (
        float(rain_mm_override)
        if rain_mm_override is not None
        else float(HEAVY_RAIN_MM)
    )

    is_fresh_reading = (
        soil_moisture is not None
        and reading_age_hours is not None
        and float(reading_age_hours) <= STALE_READING_HOURS
    )
    is_fresh_for_very_dry = (
        soil_moisture is not None
        and reading_age_hours is not None
        and float(reading_age_hours) <= effective_offline_hours
    )

    rain_mm = facts.get("rain_forecast_mm")
    rain_val = 0.0
    if not is_rain_fed and rain_mm is not None:
        try:
            rain_val = float(rain_mm)
        except (TypeError, ValueError):
            rain_val = 0.0
    heavy_rain_triggered = (
        not is_rain_fed and rain_mm is not None and rain_val >= effective_rain_mm
    )

    sched = facts.get("scheduler_decision")
    block_rule = sched.get("block_rule") if isinstance(sched, dict) else None
    heavy_rain_blocked = block_rule == "rain_heavy"

    rain_in_next_hours = facts.get("rain_in_next_hours")
    rain_only_24_48h = False
    if rain_in_next_hours is not None:
        try:
            rain_only_24_48h = int(rain_in_next_hours) >= 24
        except (TypeError, ValueError):
            rain_only_24_48h = False

    if rain_mm_override is None:
        # Default (no custom alert_rain_mm): exact pre-A-10 behavior
        suppress_very_dry_for_rain = heavy_rain_blocked
    else:
        # Custom alert_rain_mm: suppress only when rain >= effective_rain_mm AND in the <24h window
        in_soon_window = not rain_only_24_48h and (
            heavy_rain_blocked or rain_in_next_hours is not None
        )
        suppress_very_dry_for_rain = heavy_rain_triggered and in_soon_window

    # 1. very_dry (critical): pumped field, fresh reading below dry limit, not paused, not suppressed by heavy rain
    very_dry_wanted = False
    if not is_rain_fed and is_fresh_for_very_dry and not pause_active and not suppress_very_dry_for_rain:
        if dry_limit_override is not None:
            dry_limit = float(dry_limit_override)
            is_dry = float(soil_moisture) < dry_limit
        else:
            pred_input = {
                "water_source": "Pump",
                "latest_moisture_pct": soil_moisture,
                "crop": facts.get("crop"),
                "growth_stage": facts.get("crop_stage"),
            }
            is_dry = is_soil_very_dry(pred_input)
            dry_limit = facts.get("dry_limit_percent")

        if is_dry and dry_limit is not None:
            very_dry_wanted = True
            tmpl = ALERT_SENTENCES["very_dry"]
            moisture_int = int(round(float(soil_moisture)))
            dry_limit_int = int(round(float(dry_limit)))
            wanted.append({
                "alert_type": "very_dry",
                "severity": "critical",
                "message": tmpl["message"].format(
                    moisture=moisture_int,
                    dry_limit=dry_limit_int,
                ),
                "action": tmpl["action"],
                "params": {
                    "moisture": moisture_int,
                    "dry_limit": dry_limit_int,
                },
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
                "params": {},
            })
        elif float(reading_age_hours) > effective_offline_hours:
            tmpl = ALERT_SENTENCES["sensor_offline_stale"]
            age_value, age_unit = _age_parts(float(reading_age_hours))
            wanted.append({
                "alert_type": "sensor_offline",
                "severity": "warning",
                "message": tmpl["message"].format(
                    time_ago=_format_age(float(reading_age_hours)),
                ),
                "action": tmpl["action"],
                "params": {
                    "age_value": age_value,
                    "age_unit": age_unit,
                },
            })

    # 3. heavy_rain (info): non-rain-fed field with >= effective_rain_mm in next 48 hours
    if heavy_rain_triggered:
            rain_mm_int = int(round(rain_val))
            day = _format_rain_day(facts.get("rain_in_next_hours"))
            if day:
                tmpl = ALERT_SENTENCES["heavy_rain_with_day"]
                msg = tmpl["message"].format(
                    rain_mm=rain_mm_int,
                    day=day,
                )
                act = tmpl["action"]
            else:
                tmpl = ALERT_SENTENCES["heavy_rain_no_day"]
                msg = tmpl["message"].format(rain_mm=rain_mm_int)
                act = tmpl["action"]
            wanted.append({
                "alert_type": "heavy_rain",
                "severity": "info",
                "message": msg,
                "action": act,
                "params": {
                    "rain_mm": rain_mm_int,
                    "day": day,
                },
            })

    # 4. session_due (info): pumped field, no pause, not blocked, undone session starts within SESSION_DUE_MINUTES
    is_blocked = bool(sched.get("blocked", False)) if isinstance(sched, dict) else True
    if not is_rain_fed and not pause_active and not is_blocked and block_rule is None:
        sessions = sched.get("sessions", []) if isinstance(sched, dict) else []
        due_session = None
        due_start_ist = None
        due_minutes = 0

        for sess in sessions:
            if not isinstance(sess, dict) or sess.get("done"):
                continue
            dur = int(sess.get("duration_minutes") or 0)
            if dur <= 0:
                continue
            start_raw = sess.get("start")
            if not start_raw:
                continue
            try:
                start_dt = datetime.fromisoformat(str(start_raw))
            except (TypeError, ValueError):
                continue
            start_ist = _to_ist(start_dt)
            delta_sec = (start_ist - now_ist).total_seconds()
            if 0 <= delta_sec <= SESSION_DUE_MINUTES * 60:
                if due_start_ist is None or start_ist < due_start_ist:
                    due_session = sess
                    due_start_ist = start_ist
                    due_minutes = dur

        if due_session is not None and due_start_ist is not None:
            tmpl = ALERT_SENTENCES["session_due"]
            raw_field_name = facts.get("field_name")
            field_name = raw_field_name or "your field"
            wanted.append({
                "alert_type": "session_due",
                "severity": "info",
                "message": tmpl["message"].format(field_name=field_name),
                "action": tmpl["action"].format(
                    time=_format_clock_time(due_start_ist),
                    minutes=due_minutes,
                ),
                "params": {
                    "field_name": raw_field_name if raw_field_name else None,
                    "time": due_start_ist.strftime("%H:%M"),
                    "minutes": due_minutes,
                },
            })

    # 5. over_watering (warning): pumped fields only (rule A: soil too wet; rule B: too much farmer watering)
    if not is_rain_fed:
        upper_limit = facts.get("upper_limit_percent")
        if upper_limit is None:
            upper_limit = get_target_range(facts.get("crop"), facts.get("crop_stage"))[1]

        is_fresh_for_offline = (
            soil_moisture is not None
            and reading_age_hours is not None
            and float(reading_age_hours) <= effective_offline_hours
        )
        rain_24h = facts.get("rain_last_24h_mm")
        rain_24h_val = float(rain_24h) if rain_24h is not None else 0.0
        has_real_watering_24h = bool(facts.get("has_real_watering_24h", False))

        rule_a_wet = (
            has_sensor
            and is_fresh_for_offline
            and upper_limit is not None
            and float(soil_moisture) > float(upper_limit)
            and has_real_watering_24h
            and rain_24h_val < OVER_WATER_RAIN_MM_24H
        )

        minutes_24h = int(facts.get("farmer_watering_minutes_24h") or 0)
        sessions_24h = int(facts.get("farmer_watering_sessions_24h") or 0)
        rule_b_too_much = (
            minutes_24h > OVER_WATER_MINUTES_24H
            or sessions_24h >= OVER_WATER_SESSIONS_24H
        )

        if rule_a_wet or rule_b_too_much:
            reason = "wet" if rule_a_wet else "too_much"
            field_name = facts.get("field_name") or "your field"
            moisture_int = int(round(float(soil_moisture))) if soil_moisture is not None else None
            upper_limit_int = int(round(float(upper_limit))) if upper_limit is not None else None

            if reason == "wet":
                tmpl = ALERT_SENTENCES["over_watering_wet"]
                msg = tmpl["message"].format(
                    field_name=field_name,
                    moisture=moisture_int,
                    upper_limit=upper_limit_int,
                )
            else:
                tmpl = ALERT_SENTENCES["over_watering_too_much"]
                msg = tmpl["message"].format(
                    field_name=field_name,
                    minutes_24h=minutes_24h,
                    sessions_24h=sessions_24h,
                )

            wanted.append({
                "alert_type": "over_watering",
                "severity": "warning",
                "message": msg,
                "action": tmpl["action"],
                "params": {
                    "reason": reason,
                    "moisture": moisture_int,
                    "upper_limit": upper_limit_int,
                    "minutes_24h": minutes_24h,
                    "sessions_24h": sessions_24h,
                },
            })

    # 6. drought_risk (warning): early ML + trend warning before very_dry hits
    model_answer = facts.get("model_answer")
    moisture_drop_6h = facts.get("moisture_drop_6h")
    rain_blocked_sched = block_rule in ("rain_heavy", "rain")
    if (
        not is_rain_fed
        and has_sensor
        and is_fresh_reading
        and not pause_active
        and not very_dry_wanted
        and not heavy_rain_triggered
        and not rain_blocked_sched
        and isinstance(model_answer, dict)
        and model_answer.get("irrigate") is True
        and model_answer.get("probability") is not None
        and moisture_drop_6h is not None
    ):
        eff_dry_limit = (
            float(dry_limit_override)
            if dry_limit_override is not None
            else facts.get("dry_limit_percent")
        )
        if eff_dry_limit is None:
            eff_dry_limit = get_target_range(facts.get("crop"), facts.get("crop_stage"))[0]

        eff_gap = float(soil_moisture) - float(eff_dry_limit)
        try:
            prob_val = float(model_answer["probability"])
        except (TypeError, ValueError):
            prob_val = -1.0

        raw_thresh = model_answer.get("threshold")
        thresh_val = float(raw_thresh) if raw_thresh is not None else get_decision_threshold()

        if (
            0.0 <= eff_gap <= DROUGHT_RISK_GAP_PERCENT
            and float(moisture_drop_6h) >= DROUGHT_RISK_DROP_PERCENT
            and prob_val >= thresh_val
        ):
            tmpl = ALERT_SENTENCES["drought_risk"]
            field_name = facts.get("field_name") or "your field"
            moisture_int = int(round(float(soil_moisture)))
            dry_limit_int = int(round(float(eff_dry_limit)))
            drop_int = int(round(float(moisture_drop_6h)))
            raw_dur = model_answer.get("duration_minutes")
            dur_int = int(round(float(raw_dur))) if raw_dur is not None and int(round(float(raw_dur))) > 0 else None

            msg = tmpl["message"].format(
                field_name=field_name,
                moisture=moisture_int,
                dry_limit=dry_limit_int,
            )
            act = (
                tmpl["action_with_duration"].format(duration_minutes=dur_int)
                if dur_int is not None
                else tmpl["action_no_duration"]
            )
            wanted.append({
                "alert_type": "drought_risk",
                "severity": "warning",
                "message": msg,
                "action": act,
                "params": {
                    "moisture": moisture_int,
                    "dry_limit": dry_limit_int,
                    "drop_6h": drop_int,
                    "duration_minutes": dur_int,
                },
            })

    return wanted


def _compute_moisture_drop_6h(
    db: Session,
    field_id: int,
    has_sensor: bool,
    now_utc: datetime,
) -> Optional[float]:
    """Return 6-hour moisture drop (oldest minus latest) if >= 2 readings >= 2h apart, else None."""
    if not has_sensor:
        return None
    cutoff_6h = now_utc - timedelta(hours=DROUGHT_RISK_TREND_HOURS)
    readings = (
        db.query(models.SensorReading)
        .filter(
            models.SensorReading.field_id == field_id,
            models.SensorReading.time >= cutoff_6h,
            models.SensorReading.moisture_percent.isnot(None),
        )
        .order_by(models.SensorReading.time.asc())
        .all()
    )
    if len(readings) < 2:
        return None

    oldest = readings[0]
    latest = readings[-1]
    t_old = oldest.time if oldest.time.tzinfo else oldest.time.replace(tzinfo=timezone.utc)
    t_new = latest.time if latest.time.tzinfo else latest.time.replace(tzinfo=timezone.utc)
    if (t_new - t_old).total_seconds() < DROUGHT_RISK_MIN_SPAN_HOURS * 3600:
        return None

    return round(float(oldest.moisture_percent) - float(latest.moisture_percent), 2)


def _collect_over_watering_facts(
    db: Session,
    field_id: int,
    now_utc: datetime,
) -> Dict[str, Any]:
    """Read-only DB lookup of 24-hour rain and irrigation logs for over_watering rules."""
    cutoff_24h = now_utc - timedelta(hours=24)

    rain_sum = (
        db.query(func.coalesce(func.sum(models.WeatherReading.rain_mm_last_hour), 0.0))
        .filter(
            models.WeatherReading.field_id == field_id,
            models.WeatherReading.recorded_at >= cutoff_24h,
        )
        .scalar()
    )
    rain_last_24h_mm = float(rain_sum or 0.0)

    logs_24h = (
        db.query(models.IrrigationLog)
        .filter(
            models.IrrigationLog.field_id == field_id,
            or_(
                models.IrrigationLog.irrigated_at >= cutoff_24h,
                and_(
                    models.IrrigationLog.irrigated_at.is_(None),
                    models.IrrigationLog.created_at >= cutoff_24h,
                ),
            ),
        )
        .all()
    )

    has_real_watering_24h = False
    farmer_minutes_24h = 0
    farmer_sessions_24h = 0

    for log in logs_24h:
        src = (log.source or "").strip().lower()
        ev_src = (log.event_source or "").strip().lower()
        is_sensor_detected = ev_src == "sensor_detected"

        if not is_sensor_detected and (
            src in ("farmer", "auto") or ev_src in ("farmer_tap", "manual_entry")
        ):
            has_real_watering_24h = True

        if not is_sensor_detected and (
            src == "farmer" or ev_src in ("farmer_tap", "manual_entry")
        ):
            farmer_sessions_24h += 1
            if log.duration_minutes is not None:
                farmer_minutes_24h += int(log.duration_minutes)

    return {
        "rain_last_24h_mm": round(rain_last_24h_mm, 2),
        "has_real_watering_24h": has_real_watering_24h,
        "farmer_watering_minutes_24h": farmer_minutes_24h,
        "farmer_watering_sessions_24h": farmer_sessions_24h,
    }


def _apply_saved_recommendation(
    db: Session,
    field_id: int,
    facts: Dict[str, Any],
    now_utc: datetime,
) -> None:
    """Overlay active saved recommendation sessions and done state onto facts (read-only)."""
    rec_24h_cutoff = now_utc - timedelta(hours=24)
    active_rec = (
        db.query(models.Recommendation)
        .filter(
            models.Recommendation.field_id == field_id,
            models.Recommendation.status == "pending",
        )
        .order_by(models.Recommendation.created_at.desc())
        .first()
    )
    if not active_rec:
        active_rec = (
            db.query(models.Recommendation)
            .filter(
                models.Recommendation.field_id == field_id,
                models.Recommendation.status == "done",
                models.Recommendation.created_at >= rec_24h_cutoff,
            )
            .order_by(models.Recommendation.created_at.desc())
            .first()
        )
    if active_rec:
        rec_slots = slots_from_recommendation(active_rec, db=db)
        is_all_done = (
            active_rec.status == "done"
            or (len(rec_slots) > 0 and all(s.get("done") for s in rec_slots))
        )
        facts["scheduler_decision"] = {
            "blocked": False if (rec_slots and not is_all_done) else True,
            "block_rule": "all_done" if is_all_done else (None if rec_slots else "model_no_need"),
            "sessions": rec_slots,
            "all_done": is_all_done,
            "from_saved_rec": True,
        }


def _dispatch_push_async(
    farmer_id: str,
    alert_type: str,
    field_name: Optional[str],
    alert_id: Optional[int],
) -> None:
    """Send a Web Push notification for a newly committed alert in a background thread."""
    def _runner() -> None:
        push_db = None
        try:
            push_db = SessionLocal()
            send_push_to_farmer(
                db=push_db,
                farmer_id=farmer_id,
                alert_type=alert_type,
                field_name=field_name,
                alert_id=alert_id,
            )
        except Exception:
            pass
        finally:
            if push_db is not None:
                try:
                    push_db.close()
                except Exception:
                    pass

    try:
        threading.Thread(target=_runner, daemon=True).start()
    except Exception:
        pass


def _dispatch_sms_async(
    farmer_id: str,
    alert_type: str,
    field_name: Optional[str],
    alert_id: Optional[int],
    params: Optional[Dict[str, Any]],
) -> None:
    """Send an SMS alert for a newly committed alert in a separate daemon thread."""
    def _runner() -> None:
        sms_db = None
        try:
            sms_db = SessionLocal()
            send_alert_sms_to_farmer(
                db=sms_db,
                farmer_id=farmer_id,
                alert_type=alert_type,
                field_name=field_name,
                alert_id=alert_id,
                params=params,
            )
        except Exception:
            pass
        finally:
            if sms_db is not None:
                try:
                    sms_db.close()
                except Exception:
                    pass

    try:
        threading.Thread(target=_runner, daemon=True).start()
    except Exception:
        pass


def _dispatch_email_async(
    field_id: int,
    alert_type: str,
    field_name: Optional[str],
    alert_id: Optional[int],
    message: str,
    action: str,
    created_at: Optional[datetime],
) -> None:
    """Send supervisor emails for a newly committed alert in a separate daemon thread."""
    def _runner() -> None:
        email_db = None
        try:
            email_db = SessionLocal()
            send_alert_emails_for_field(
                db=email_db,
                field_id=field_id,
                alert_type=alert_type,
                field_name=field_name,
                alert_id=alert_id,
                message=message,
                action=action,
                created_at=created_at,
            )
        except Exception:
            pass
        finally:
            if email_db is not None:
                try:
                    email_db.close()
                except Exception:
                    pass

    try:
        threading.Thread(target=_runner, daemon=True).start()
    except Exception:
        pass


def sync_alerts_for_field(
    db: Session,
    field: models.Field,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Evaluate alert rules for a field (read-only) and reconcile saved Alert rows.

    - Creates a new active row for any wanted alert without an active row.
    - Leaves existing active rows untouched (no duplicates, keeps created_at).
    - Marks active rows as 'resolved' with resolved_at when no longer wanted.
    - Never calls the weather API, never writes outside alerts, rolls back on DB
      errors, and never raises to the caller.
    """
    created: List[str] = []
    created_alerts: List[models.Alert] = []
    resolved: List[str] = []

    try:
        now_utc = _to_ist(now).astimezone(timezone.utc) if now is not None else datetime.now(timezone.utc)

        facts = get_field_facts(db, field)
        facts["alert_dry_limit"] = getattr(field, "alert_dry_limit", None)
        facts["alert_offline_hours"] = getattr(field, "alert_offline_hours", None)
        facts["alert_rain_mm"] = getattr(field, "alert_rain_mm", None)
        facts["upper_limit_percent"] = get_target_range(
            facts.get("crop"), facts.get("crop_stage")
        )[1]
        facts["moisture_drop_6h"] = _compute_moisture_drop_6h(
            db, field.id, bool(getattr(field, "has_sensor", False)), now_utc
        )
        facts.update(_collect_over_watering_facts(db, field.id, now_utc))
        _apply_saved_recommendation(db, field.id, facts, now_utc)
        wanted = evaluate_alert_rules(facts, now=now)
        wanted_by_type = {a["alert_type"]: a for a in wanted}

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
                if alert_type == "session_due":
                    cutoff_12h = now_utc - timedelta(hours=12)
                    already_resolved = (
                        db.query(models.Alert)
                        .filter(
                            models.Alert.field_id == field.id,
                            models.Alert.alert_type == "session_due",
                            models.Alert.status == "resolved",
                            models.Alert.action == alert_data["action"],
                            models.Alert.resolved_at >= cutoff_12h,
                        )
                        .first()
                    )
                    if already_resolved is not None:
                        continue

                new_alert = models.Alert(
                    farmer_id=field.farmer_id,
                    field_id=field.id,
                    alert_type=alert_type,
                    severity=alert_data["severity"],
                    message=alert_data["message"],
                    action=alert_data["action"],
                    params=alert_data.get("params"),
                    status="active",
                )
                db.add(new_alert)
                created.append(alert_type)
                created_alerts.append(new_alert)

        if created or resolved:
            db.commit()

        for alert_obj in created_alerts:
            _dispatch_push_async(
                farmer_id=field.farmer_id,
                alert_type=alert_obj.alert_type,
                field_name=field.nickname,
                alert_id=alert_obj.id,
            )
            _dispatch_sms_async(
                farmer_id=field.farmer_id,
                alert_type=alert_obj.alert_type,
                field_name=field.nickname,
                alert_id=alert_obj.id,
                params=alert_obj.params,
            )
            _dispatch_email_async(
                field_id=field.id,
                alert_type=alert_obj.alert_type,
                field_name=field.nickname,
                alert_id=alert_obj.id,
                message=alert_obj.message,
                action=alert_obj.action,
                created_at=alert_obj.created_at,
            )

        return {"created": created, "resolved": resolved}
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        print(f"[alerts] sync_alerts_for_field failed: {exc.__class__.__name__}")
        return {"created": [], "resolved": [], "error": True}
