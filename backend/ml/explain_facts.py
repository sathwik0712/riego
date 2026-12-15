"""Read-only fact collector for explaining a field's irrigation advice.

get_field_facts(db, field) -> dict

Collects every plain-value fact needed to explain why a field should or
should not be irrigated today.

STRICT READ-ONLY CONTRACT
--------------------------
* Never calls fetch_field_weather (which calls the OpenWeatherMap API AND
  writes WeatherReading + ForecastSnapshot rows on a cache-miss).
* Reads only the most recent ForecastSnapshot row that is already saved in
  the database — no network call, no db.add, no db.commit.
* predict_for_field is read-only (no DB writes).
* Never calls ensure_recommendation or any function that saves a
  recommendation.
* Safe to call inside a rolled-back transaction.

All numbers come from values the app already computes; none are invented.
When a fact is unavailable the dict entry is set to None and a short
string is appended to data_problems.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import sys

# ---------------------------------------------------------------------------
# Path bootstrap – same pattern as predict.py so imports work from any cwd
# ---------------------------------------------------------------------------
_ML_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _ML_DIR.parent
for _p in (str(_BACKEND_DIR), str(_ML_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import models  # noqa: E402
import services.sensor as sensor_service  # noqa: E402
from growth import get_growth_stage  # noqa: E402
from crop_targets import get_target_range  # noqa: E402
from ml.predict import (  # noqa: E402
    _tz_aware,
    _irrigation_history,
    MAX_READING_AGE_MINUTES,
    predict_for_field,
)
from ml.scheduler import (  # noqa: E402
    build_plan,
    is_soil_very_dry,
    HEAVY_RAIN_MM,
    HEAVY_RAIN_THRESHOLD_MM,
)
from services.auto_recommend import PAUSE_AFTER_DONE_HOURS  # noqa: E402

from sqlalchemy import or_
from sqlalchemy.orm import Session

# 48-hour forecast horizon (matches MAX_PLAN_HORIZON_HOURS in scheduler)
_RAIN_HORIZON_HOURS = 48


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _load_daily_forecast(db: Session, field_id: int) -> Optional[List[Dict[str, Any]]]:
    """Return the daily_summary list from the most recent ForecastSnapshot,
    or None if no snapshot exists.  Pure read — no network, no DB write."""
    snap = (
        db.query(models.ForecastSnapshot)
        .filter(models.ForecastSnapshot.field_id == field_id)
        .order_by(models.ForecastSnapshot.fetched_at.desc())
        .first()
    )
    if snap is not None and isinstance(snap.daily_summary, list):
        return snap.daily_summary
    return None


def _rain_48h_from_forecast(forecast: List[Dict[str, Any]]) -> float:
    """Sum total_rain_mm for the first two daily forecast entries (≈ next 48 h).
    Uses the same daily_summary structure written by fetch_field_weather.
    Returns 0.0 when forecast has no rain data.
    """
    total = 0.0
    for entry in forecast[:2]:
        if isinstance(entry, dict):
            val = entry.get("total_rain_mm")
            if val is not None:
                try:
                    total += float(val)
                except (TypeError, ValueError):
                    pass
    return round(total, 2)


def _first_rain_hour_in_48h(forecast: List[Dict[str, Any]]) -> Optional[int]:
    """Return the approximate hour offset (from now) of the first daily
    forecast entry that has rain, **only within the 48-hour window**.

    Daily entries are assumed to start at 0 h, 24 h, 48 h, … from now.
    An entry at day_idx is at approximately day_idx * 24 hours.
    If the first rain is at day_idx >= 2 (i.e. ≥ 48 h away), return None.

    Returns None when no rain is forecast within the 48-hour window.
    """
    for day_idx, entry in enumerate(forecast):
        if not isinstance(entry, dict):
            continue
        # Only look inside the 48-hour window
        approx_hour = day_idx * 24
        if approx_hour >= _RAIN_HORIZON_HOURS:
            break
        total_rain = entry.get("total_rain_mm", 0.0)
        rain_expected = entry.get("rain_expected", False)
        try:
            has_rain = (float(total_rain) > 0.0) or bool(rain_expected)
        except (TypeError, ValueError):
            has_rain = bool(rain_expected)
        if has_rain:
            return approx_hour
    return None


def _irrigation_type(field: models.Field) -> str:
    """Classify the field irrigation type as 'sensor', 'manual', or 'rain-fed'."""
    ws = (field.water_source or "").strip().lower()
    if ws == "rain-fed":
        return "rain-fed"
    if field.has_sensor:
        return "sensor"
    return "manual"


def _scheduler_decision(
    field: models.Field,
    pred: Optional[Dict[str, Any]],
    daily_forecast: Optional[List[Dict[str, Any]]],
    pause_active: bool,
    rain_48h_mm: float,
    has_reading: bool,
    is_rain_fed: bool,
    is_soil_dry: bool,
) -> Dict[str, Any]:
    """
    Describe what today's plan says for this field: session times or the
    blocking rule that suppressed irrigation.

    Returns a dict with:
      - blocked (bool)
      - block_rule (str | None): one of:
            'rain-fed'              field is rain-fed
            'no_reading'            no soil moisture reading available
            'pause'                 6-hour post-irrigation pause is active
            'no_prediction'         model could not run (stale/missing/error)
            'rain_heavy'            rain >= 20 mm in 48 h, irrigation blocked
            'rain_moderate_not_dry' rain >= 5 mm but < 20 mm and soil not dry
            None                    not blocked
      - sessions (list of {start, duration_minutes, reason})
    """
    if is_rain_fed:
        return {"blocked": True, "block_rule": "rain-fed", "sessions": []}

    if not has_reading:
        return {"blocked": True, "block_rule": "no_reading", "sessions": []}

    if pause_active:
        return {"blocked": True, "block_rule": "pause", "sessions": []}

    if pred is None or pred.get("status") != "ok":
        return {"blocked": True, "block_rule": "no_prediction", "sessions": []}

    # Heavy rain unconditionally blocks (>= 20 mm in 48 h)
    if rain_48h_mm >= HEAVY_RAIN_MM:
        return {"blocked": True, "block_rule": "rain_heavy", "sessions": []}

    # Moderate rain (>= 5 mm but < 20 mm) blocks unless soil is very dry
    if rain_48h_mm >= HEAVY_RAIN_THRESHOLD_MM and not is_soil_dry:
        return {"blocked": True, "block_rule": "rain_moderate_not_dry", "sessions": []}

    # Build plan using the scheduler (read-only: build_plan never writes)
    slots = build_plan(pred, daily_forecast=daily_forecast)
    active_sessions = [
        {
            "start": s["start"],
            "duration_minutes": s["duration_minutes"],
            "reason": s.get("reason", ""),
        }
        for s in slots
        if s.get("duration_minutes", 0) > 0
    ]

    # All slots were rain-skipped inside build_plan
    if not active_sessions and pred.get("should_irrigate") and slots:
        return {"blocked": True, "block_rule": "rain_heavy", "sessions": []}

    return {"blocked": False, "block_rule": None, "sessions": active_sessions}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_field_facts(db: Session, field: models.Field) -> Dict[str, Any]:
    """
    Collect every plain-value fact needed to explain a field's irrigation advice.

    STRICT READ-ONLY: never writes, adds, or changes any database row.
    Does not call fetch_field_weather (which writes WeatherReading and
    ForecastSnapshot rows and calls the OpenWeatherMap API).
    Does not call ensure_recommendation.

    Parameters
    ----------
    db    : SQLAlchemy Session (may be inside a rolled-back transaction).
    field : models.Field ORM object.

    Returns
    -------
    dict with keys:
        field_name              str
        crop                    str
        crop_stage              str | None
        irrigation_type         'sensor' | 'manual' | 'rain-fed'
        soil_moisture_percent   float | None
        reading_age_hours       float | None   – hours old the reading is
        dry_limit_percent       float          – from get_target_range
        moisture_gap            float | None   – moisture minus dry_limit
                                                 (negative = too dry)
        rain_forecast_mm        float          – 48-h total from saved snapshot
        rain_in_next_hours      int | None     – approx hour of first rain
                                                 within 48 h, None if none
        last_watering           float | None   – hours since last irrigation log
        pause_active            bool           – true if 6-h pause is active
        model_answer            dict | None    – {irrigate, probability,
                                                  duration_minutes} or None
        model_answer_skip_reason str | None    – plain reason when model_answer
                                                  is None
        scheduler_decision      dict           – {blocked, block_rule, sessions}
        data_problems           list[str]      – short strings for missing/old facts
    """
    now_utc = datetime.now(timezone.utc)
    data_problems: List[str] = []

    # ------------------------------------------------------------------
    # 1. Basic field metadata
    # ------------------------------------------------------------------
    field_name = field.nickname or f"Field {field.id}"
    crop = field.crop
    crop_stage = get_growth_stage(field.sowing_date, field.crop)
    if crop_stage == "Not sown yet":
        crop_stage = None
        data_problems.append("Field not sown yet; growth stage unknown")

    # ------------------------------------------------------------------
    # 2. Soil moisture reading  (sensor_service.get_field_latest_sensor_reading
    #    is read-only: it only SELECTs from sensor_readings)
    # ------------------------------------------------------------------
    sensor_info = sensor_service.get_field_latest_sensor_reading(db, field)
    soil_moisture_percent: Optional[float] = sensor_info.get("moisture_percent")
    reading_age_hours: Optional[float] = None
    has_reading = soil_moisture_percent is not None
    sensor_source: Optional[str] = sensor_info.get("source")  # 'sensor' | 'manual' | None

    if has_reading:
        age_minutes = sensor_info.get("age_minutes")
        if age_minutes is not None:
            reading_age_hours = round(float(age_minutes) / 60.0, 2)
    else:
        sensor_status = sensor_info.get("status", "no_data")
        if sensor_status == "no_sensor":
            data_problems.append("No sensor installed; soil moisture unavailable")
        else:
            data_problems.append("No soil moisture reading available")

    irr_type = _irrigation_type(field)
    is_rain_fed = irr_type == "rain-fed"

    # ------------------------------------------------------------------
    # 3. Dry limit from crop_targets  (pure in-memory lookup, no DB)
    # ------------------------------------------------------------------
    dry_limit_percent, _good_limit = get_target_range(crop, crop_stage)

    # ------------------------------------------------------------------
    # 4. Moisture gap (negative means soil drier than dry limit)
    # ------------------------------------------------------------------
    moisture_gap: Optional[float] = None
    if has_reading and soil_moisture_percent is not None:
        moisture_gap = round(float(soil_moisture_percent) - dry_limit_percent, 2)

    # ------------------------------------------------------------------
    # 5. Forecast — read-only from ForecastSnapshot table, NO API call
    # ------------------------------------------------------------------
    daily_forecast: Optional[List[Dict[str, Any]]] = _load_daily_forecast(db, field.id)
    if daily_forecast is None:
        data_problems.append("No saved weather forecast; forecast_snapshots table has no row for this field")

    rain_forecast_mm: float = 0.0
    rain_in_next_hours: Optional[int] = None
    if daily_forecast is not None:
        rain_forecast_mm = _rain_48h_from_forecast(daily_forecast)
        rain_in_next_hours = _first_rain_hour_in_48h(daily_forecast)

    # ------------------------------------------------------------------
    # 6. Irrigation history  (_irrigation_history is read-only SELECT)
    # ------------------------------------------------------------------
    hours_since_last, _last_minutes, _minutes_7d = _irrigation_history(db, field.id)
    last_watering: Optional[float] = hours_since_last
    if last_watering is None:
        data_problems.append("No irrigation log found; field may never have been watered")

    # ------------------------------------------------------------------
    # 7. Pause (6-hour post-irrigation pause) — read-only SELECT
    # ------------------------------------------------------------------
    pause_cutoff = now_utc - timedelta(hours=PAUSE_AFTER_DONE_HOURS)
    recent_log = (
        db.query(models.IrrigationLog)
        .filter(
            models.IrrigationLog.field_id == field.id,
            or_(
                models.IrrigationLog.irrigated_at >= pause_cutoff,
                models.IrrigationLog.created_at >= pause_cutoff,
            ),
        )
        .order_by(models.IrrigationLog.id.desc())
        .first()
    )
    pause_active = recent_log is not None
    if last_watering is None and recent_log is not None:
        ref_dt = _tz_aware(recent_log.irrigated_at) or _tz_aware(recent_log.created_at)
        if ref_dt is not None:
            last_watering = round(max(0.0, (now_utc - ref_dt).total_seconds() / 3600.0), 2)

    # ------------------------------------------------------------------
    # 8. Model answer  (predict_for_field is read-only)
    # ------------------------------------------------------------------
    model_answer: Optional[Dict[str, Any]] = None
    model_answer_skip_reason: Optional[str] = None
    pred_result: Optional[Dict[str, Any]] = None   # kept for scheduler below

    if not has_reading:
        model_answer_skip_reason = "No soil moisture reading; model cannot run"
    elif reading_age_hours is not None and reading_age_hours > (MAX_READING_AGE_MINUTES / 60.0):
        model_answer_skip_reason = (
            f"Soil moisture reading is {reading_age_hours:.1f} h old "
            f"(older than {MAX_READING_AGE_MINUTES // 60} h); model skipped"
        )
        data_problems.append(model_answer_skip_reason)
    else:
        pred_result = predict_for_field(db, field.id, read_only=True)
        status = pred_result.get("status")
        if status == "ok":
            model_answer = {
                "irrigate": bool(pred_result.get("should_irrigate")),
                "probability": pred_result.get("probability"),
                "duration_minutes": pred_result.get("duration_minutes"),
            }
        elif status == "stale_reading":
            model_answer_skip_reason = pred_result.get("message", "Reading stale; model skipped")
            data_problems.append(model_answer_skip_reason)
        elif status == "not_enough_data":
            model_answer_skip_reason = pred_result.get("message", "Not enough data for model")
            data_problems.append(model_answer_skip_reason)
        else:
            model_answer_skip_reason = pred_result.get("message", f"Model error: {status}")
            data_problems.append(model_answer_skip_reason)

    # ------------------------------------------------------------------
    # 9. is_soil_very_dry (uses scheduler helper with the prediction dict)
    # ------------------------------------------------------------------
    is_soil_dry_flag = False
    if pred_result and pred_result.get("status") == "ok":
        is_soil_dry_flag = is_soil_very_dry(pred_result)

    # ------------------------------------------------------------------
    # 10. Scheduler decision  (build_plan is read-only, never writes)
    # ------------------------------------------------------------------
    sched = _scheduler_decision(
        field=field,
        pred=pred_result,
        daily_forecast=daily_forecast,
        pause_active=pause_active,
        rain_48h_mm=rain_forecast_mm,
        has_reading=has_reading,
        is_rain_fed=is_rain_fed,
        is_soil_dry=is_soil_dry_flag,
    )

    # ------------------------------------------------------------------
    # 11. Assemble and return
    # ------------------------------------------------------------------
    return {
        "field_name": field_name,
        "crop": crop,
        "crop_stage": crop_stage,
        "irrigation_type": irr_type,
        "soil_moisture_percent": soil_moisture_percent,
        "reading_age_hours": reading_age_hours,
        "dry_limit_percent": dry_limit_percent,
        "moisture_gap": moisture_gap,
        "rain_forecast_mm": rain_forecast_mm,
        "rain_in_next_hours": rain_in_next_hours,
        "last_watering": last_watering,
        "pause_active": pause_active,
        "model_answer": model_answer,
        "model_answer_skip_reason": model_answer_skip_reason,
        "scheduler_decision": sched,
        "data_problems": data_problems,
    }
