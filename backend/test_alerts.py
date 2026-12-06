"""Tests for the alert engine (alerts_config.py and services/alerts.py).

Covers:
1. Pure rule evaluation tests (evaluate_alert_rules) across all edge cases.
2. Sentence quality checks (<= 15 words, no banned words, no invented numbers).
3. Database reconciliation tests (sync_alerts_for_field) inside a rolled-back
   transaction: idempotency, resolution with resolved_at, re-creation when
   condition returns, and DB failure rollback leaving the session usable.
4. All 9 table row counts compared on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_alerts.py
"""

import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models
from alerts_config import HEAVY_RAIN_MM, STALE_READING_HOURS
from database import SessionLocal, engine
from ml.explain_rules import build_explanation
from services.alerts import evaluate_alert_rules, sync_alerts_for_field

ALL_TABLES = [
    ("farmers", models.Farmer),
    ("auth_tokens", models.AuthToken),
    ("fields", models.Field),
    ("sensor_readings", models.SensorReading),
    ("weather_readings", models.WeatherReading),
    ("forecast_snapshots", models.ForecastSnapshot),
    ("recommendations", models.Recommendation),
    ("irrigation_logs", models.IrrigationLog),
    ("alerts", models.Alert),
]

BANNED_WORDS = [
    "model",
    "probability",
    "threshold",
    "gap",
    "forecast",
    "sensor reading",
    "data",
    "scheduler",
    "prediction",
    "skip",
]


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict) -> None:
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


def _allowed_numbers_from_facts(facts: dict) -> set:
    allowed = set()
    for key in ("soil_moisture_percent", "dry_limit_percent", "rain_forecast_mm"):
        val = facts.get(key)
        if val is not None:
            allowed.add(int(round(float(val))))
    age_h = facts.get("reading_age_hours")
    if age_h is not None:
        h = float(age_h)
        if h < 48.0:
            allowed.add(max(1, int(round(h))))
        else:
            allowed.add(max(1, int(round(h / 24.0))))
    return allowed


def _assert_sentence_ok(text_val: str, facts: dict, check_numbers: bool = True) -> None:
    words = text_val.split()
    assert len(words) <= 15, f"Sentence > 15 words ({len(words)}): {text_val!r}"
    lowered = text_val.lower()
    for banned in BANNED_WORDS:
        if " " in banned:
            assert banned not in lowered, f"Banned phrase {banned!r} in {text_val!r}"
        else:
            assert re.search(rf"\b{re.escape(banned)}\b", lowered) is None, (
                f"Banned word {banned!r} in {text_val!r}"
            )
    if check_numbers:
        allowed = _allowed_numbers_from_facts(facts)
        for num_str in re.findall(r"\d+", text_val):
            num = int(num_str)
            assert num in allowed, (
                f"Number {num} in {text_val!r} not found in allowed facts {allowed}"
            )


def _base_facts(**overrides) -> dict:
    facts = {
        "field_name": "North field",
        "crop": "Wheat",
        "crop_stage": "Vegetative",
        "irrigation_type": "sensor",
        "soil_moisture_percent": 60.0,
        "reading_age_hours": 1.0,
        "dry_limit_percent": 50.0,
        "moisture_gap": 10.0,
        "rain_forecast_mm": 0.0,
        "rain_in_next_hours": None,
        "last_watering": 24.0,
        "pause_active": False,
        "scheduler_decision": {
            "blocked": False,
            "block_rule": None,
            "sessions": [],
        },
    }
    facts.update(overrides)
    return facts


def run_pure_rule_tests() -> None:
    print("\n=== PURE RULE TESTS ===")

    # 1. very_dry (critical)
    f_dry = _base_facts(soil_moisture_percent=20.0, reading_age_hours=2.0, pause_active=False)
    alerts_dry = evaluate_alert_rules(f_dry)
    assert len(alerts_dry) == 1 and alerts_dry[0]["alert_type"] == "very_dry"
    assert alerts_dry[0]["severity"] == "critical"
    assert alerts_dry[0]["params"] == {"moisture": 20, "dry_limit": 50}
    _assert_sentence_ok(alerts_dry[0]["message"], f_dry, check_numbers=True)
    _assert_sentence_ok(alerts_dry[0]["action"], f_dry, check_numbers=False)
    print(f"  [very_dry]             msg={alerts_dry[0]['message']!r} | action={alerts_dry[0]['action']!r}")

    # 2. sensor_offline stale (< 48 h -> hours) and NOT very_dry even if moisture is low
    f_stale_h = _base_facts(
        irrigation_type="sensor",
        soil_moisture_percent=15.0,
        reading_age_hours=float(STALE_READING_HOURS + 4),
    )
    alerts_stale_h = evaluate_alert_rules(f_stale_h)
    assert [a["alert_type"] for a in alerts_stale_h] == ["sensor_offline"], (
        f"Expected only sensor_offline, got {alerts_stale_h}"
    )
    assert alerts_stale_h[0]["severity"] == "warning"
    assert "hours" in alerts_stale_h[0]["message"]
    assert alerts_stale_h[0]["params"] == {"age_value": STALE_READING_HOURS + 4, "age_unit": "hour"}
    _assert_sentence_ok(alerts_stale_h[0]["message"], f_stale_h, check_numbers=True)
    _assert_sentence_ok(alerts_stale_h[0]["action"], f_stale_h, check_numbers=False)
    print(f"  [sensor_offline <48h]  msg={alerts_stale_h[0]['message']!r} | action={alerts_stale_h[0]['action']!r}")

    # 3. sensor_offline stale (>= 48 h -> days)
    f_stale_d = _base_facts(irrigation_type="sensor", soil_moisture_percent=55.0, reading_age_hours=72.0)
    alerts_stale_d = evaluate_alert_rules(f_stale_d)
    assert [a["alert_type"] for a in alerts_stale_d] == ["sensor_offline"]
    assert "days" in alerts_stale_d[0]["message"]
    assert alerts_stale_d[0]["params"] == {"age_value": 3, "age_unit": "day"}
    _assert_sentence_ok(alerts_stale_d[0]["message"], f_stale_d, check_numbers=True)
    _assert_sentence_ok(alerts_stale_d[0]["action"], f_stale_d, check_numbers=False)
    print(f"  [sensor_offline >=48h] msg={alerts_stale_d[0]['message']!r} | action={alerts_stale_d[0]['action']!r}")

    # 4. sensor never reported
    f_never = _base_facts(irrigation_type="sensor", soil_moisture_percent=None, reading_age_hours=None)
    alerts_never = evaluate_alert_rules(f_never)
    assert [a["alert_type"] for a in alerts_never] == ["sensor_offline"]
    assert alerts_never[0]["params"] == {}
    _assert_sentence_ok(alerts_never[0]["message"], f_never, check_numbers=True)
    _assert_sentence_ok(alerts_never[0]["action"], f_never, check_numbers=False)
    print(f"  [sensor_offline never] msg={alerts_never[0]['message']!r} | action={alerts_never[0]['action']!r}")

    # 5. heavy_rain today & tomorrow
    f_rain_today = _base_facts(rain_forecast_mm=25.0, rain_in_next_hours=0)
    alerts_rain_today = evaluate_alert_rules(f_rain_today)
    assert [a["alert_type"] for a in alerts_rain_today] == ["heavy_rain"]
    assert alerts_rain_today[0]["severity"] == "info"
    assert "today" in alerts_rain_today[0]["message"]
    assert alerts_rain_today[0]["params"] == {"rain_mm": 25, "day": "today"}
    _assert_sentence_ok(alerts_rain_today[0]["message"], f_rain_today, check_numbers=True)
    _assert_sentence_ok(alerts_rain_today[0]["action"], f_rain_today, check_numbers=False)
    print(f"  [heavy_rain today]     msg={alerts_rain_today[0]['message']!r} | action={alerts_rain_today[0]['action']!r}")

    f_rain_tmrw = _base_facts(rain_forecast_mm=30.0, rain_in_next_hours=24)
    alerts_rain_tmrw = evaluate_alert_rules(f_rain_tmrw)
    assert [a["alert_type"] for a in alerts_rain_tmrw] == ["heavy_rain"]
    assert "tomorrow" in alerts_rain_tmrw[0]["message"]
    assert alerts_rain_tmrw[0]["params"] == {"rain_mm": 30, "day": "tomorrow"}
    _assert_sentence_ok(alerts_rain_tmrw[0]["message"], f_rain_tmrw, check_numbers=True)
    _assert_sentence_ok(alerts_rain_tmrw[0]["action"], f_rain_tmrw, check_numbers=False)
    print(f"  [heavy_rain tomorrow]  msg={alerts_rain_tmrw[0]['message']!r} | action={alerts_rain_tmrw[0]['action']!r}")

    f_rain_noday = _base_facts(rain_forecast_mm=28.0, rain_in_next_hours=None)
    alerts_rain_noday = evaluate_alert_rules(f_rain_noday)
    assert [a["alert_type"] for a in alerts_rain_noday] == ["heavy_rain"]
    assert alerts_rain_noday[0]["params"] == {"rain_mm": 28, "day": None}
    _assert_sentence_ok(alerts_rain_noday[0]["message"], f_rain_noday, check_numbers=True)
    _assert_sentence_ok(alerts_rain_noday[0]["action"], f_rain_noday, check_numbers=False)
    print(f"  [heavy_rain no day]    msg={alerts_rain_noday[0]['message']!r} | action={alerts_rain_noday[0]['action']!r}")

    # 6. Negative / suppression cases
    # Rain-fed field gets NO very_dry and NO heavy_rain
    f_rainfed = _base_facts(
        irrigation_type="rain-fed",
        soil_moisture_percent=10.0,
        reading_age_hours=1.0,
        rain_forecast_mm=40.0,
        rain_in_next_hours=0,
    )
    assert evaluate_alert_rules(f_rainfed) == [], f"Expected [], got {evaluate_alert_rules(f_rainfed)}"

    # Manual field never gets sensor_offline (stale or missing)
    f_manual_stale = _base_facts(irrigation_type="manual", soil_moisture_percent=55.0, reading_age_hours=100.0)
    assert evaluate_alert_rules(f_manual_stale) == []
    f_manual_none = _base_facts(irrigation_type="manual", soil_moisture_percent=None, reading_age_hours=None)
    assert evaluate_alert_rules(f_manual_none) == []

    # Pause active gives NO very_dry
    f_paused = _base_facts(soil_moisture_percent=15.0, reading_age_hours=1.0, pause_active=True)
    assert evaluate_alert_rules(f_paused) == []

    # Rain just under limit gives nothing
    f_under_rain = _base_facts(rain_forecast_mm=float(HEAVY_RAIN_MM) - 0.1, rain_in_next_hours=0)
    assert evaluate_alert_rules(f_under_rain) == []

    # 7. Very dry soil + 25 mm heavy rain -> only heavy_rain, no very_dry
    f_dry_heavy_rain = _base_facts(
        soil_moisture_percent=15.0,
        reading_age_hours=1.0,
        rain_forecast_mm=25.0,
        rain_in_next_hours=0,
        scheduler_decision={"blocked": True, "block_rule": "rain_heavy", "sessions": []},
    )
    alerts_dry_heavy = evaluate_alert_rules(f_dry_heavy_rain)
    assert [a["alert_type"] for a in alerts_dry_heavy] == ["heavy_rain"], (
        f"Expected only heavy_rain, got {alerts_dry_heavy}"
    )
    _assert_sentence_ok(alerts_dry_heavy[0]["message"], f_dry_heavy_rain, check_numbers=True)
    _assert_sentence_ok(alerts_dry_heavy[0]["action"], f_dry_heavy_rain, check_numbers=False)
    print(f"  [dry + 25mm rain]      alerts={[(a['alert_type'], a['message']) for a in alerts_dry_heavy]}")

    # 8. Very dry soil + 12 mm moderate rain -> very_dry is still raised
    f_dry_mod_rain = _base_facts(
        soil_moisture_percent=15.0,
        reading_age_hours=1.0,
        rain_forecast_mm=12.0,
        rain_in_next_hours=0,
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": "2026-12-02T06:00:00+05:30", "duration_minutes": 20, "reason": "short"}],
        },
    )
    alerts_dry_mod = evaluate_alert_rules(f_dry_mod_rain)
    assert [a["alert_type"] for a in alerts_dry_mod] == ["very_dry"], (
        f"Expected only very_dry, got {alerts_dry_mod}"
    )
    _assert_sentence_ok(alerts_dry_mod[0]["message"], f_dry_mod_rain, check_numbers=True)
    _assert_sentence_ok(alerts_dry_mod[0]["action"], f_dry_mod_rain, check_numbers=False)
    print(f"  [dry + 12mm rain]      alerts={[(a['alert_type'], a['message']) for a in alerts_dry_mod]}")

    # 8b. Very dry soil + 25 mm rain ONLY in 24-48h window where scheduler allows watering today
    # (block_rule is None, session scheduled today) -> very_dry must follow the scheduler and still be raised.
    f_dry_rain_24_48 = _base_facts(
        soil_moisture_percent=15.0,
        reading_age_hours=1.0,
        rain_forecast_mm=25.0,
        rain_in_next_hours=24,
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": "2026-12-02T18:00:00+05:30", "duration_minutes": 30, "reason": "today"}],
        },
    )
    alerts_dry_24_48 = evaluate_alert_rules(f_dry_rain_24_48)
    types_24_48 = [a["alert_type"] for a in alerts_dry_24_48]
    assert "very_dry" in types_24_48 and "heavy_rain" in types_24_48, (
        f"Expected both very_dry and heavy_rain when scheduler allows watering today, got {alerts_dry_24_48}"
    )
    for a in alerts_dry_24_48:
        _assert_sentence_ok(a["message"], f_dry_rain_24_48, check_numbers=True)
        _assert_sentence_ok(a["action"], f_dry_rain_24_48, check_numbers=False)
        assert "skip" not in a["message"].lower() and "skip" not in a["action"].lower()
    print(f"  [dry + 25mm 24-48h]    alerts={[(a['alert_type'], a['message'], a['action']) for a in alerts_dry_24_48]}")

    # 9. session_due pure rule tests (fixed IST time)
    ist = ZoneInfo("Asia/Kolkata")
    fixed_now = datetime(2026, 12, 3, 5, 50, 0, tzinfo=ist)
    session_6am = (fixed_now + timedelta(minutes=10)).isoformat()   # 6:00 AM (+10 min)
    session_610 = (fixed_now + timedelta(minutes=20)).isoformat()   # 6:10 AM (+20 min)
    session_past = (fixed_now - timedelta(minutes=5)).isoformat()   # 5:45 AM (-5 min)

    # 9a. Session in 10 minutes -> raises session_due
    f_due = _base_facts(
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": session_6am, "duration_minutes": 30, "done": False}],
        },
    )
    alerts_due = evaluate_alert_rules(f_due, now=fixed_now)
    assert [a["alert_type"] for a in alerts_due] == ["session_due"], f"Got {alerts_due}"
    assert alerts_due[0]["severity"] == "info"
    assert alerts_due[0]["message"] == "Watering is due soon for North field."
    assert alerts_due[0]["action"] == "Start at 6:00 AM and water for 30 minutes."
    assert alerts_due[0]["params"] == {"field_name": "North field", "time": "06:00", "minutes": 30}
    _assert_sentence_ok(alerts_due[0]["message"], f_due, check_numbers=False)
    _assert_sentence_ok(alerts_due[0]["action"], f_due, check_numbers=False)
    print(f"  [session_due 10m]      msg={alerts_due[0]['message']!r} | action={alerts_due[0]['action']!r}")

    # 9a-fallback. session_due with None field_name uses "your field" in message and null in params
    evening_now = datetime(2026, 12, 3, 17, 50, 0, tzinfo=ist)
    session_6pm = (evening_now + timedelta(minutes=10)).isoformat()
    f_due_noname = _base_facts(
        field_name=None,
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": session_6pm, "duration_minutes": 45, "done": False}],
        },
    )
    alerts_due_noname = evaluate_alert_rules(f_due_noname, now=evening_now)
    assert [a["alert_type"] for a in alerts_due_noname] == ["session_due"]
    assert alerts_due_noname[0]["message"] == "Watering is due soon for your field."
    assert alerts_due_noname[0]["action"] == "Start at 6:00 PM and water for 45 minutes."
    assert alerts_due_noname[0]["params"] == {"field_name": None, "time": "18:00", "minutes": 45}

    # 9b. Session in 20 minutes -> does NOT raise
    f_20m = _base_facts(
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": session_610, "duration_minutes": 30, "done": False}],
        },
    )
    assert evaluate_alert_rules(f_20m, now=fixed_now) == []

    # 9c. Already started (5 minutes ago) -> does NOT raise
    f_past = _base_facts(
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": session_past, "duration_minutes": 30, "done": False}],
        },
    )
    assert evaluate_alert_rules(f_past, now=fixed_now) == []

    # 9d. Done session -> does NOT raise
    f_done = _base_facts(
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": session_6am, "duration_minutes": 30, "done": True}],
        },
    )
    assert evaluate_alert_rules(f_done, now=fixed_now) == []

    # 9e. Pump-less (rain-fed) field -> does NOT raise
    f_rf_due = _base_facts(
        irrigation_type="rain-fed",
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": session_6am, "duration_minutes": 30, "done": False}],
        },
    )
    assert evaluate_alert_rules(f_rf_due, now=fixed_now) == []

    # 9f. Paused field -> does NOT raise
    f_paused_due = _base_facts(
        pause_active=True,
        scheduler_decision={
            "blocked": False,
            "block_rule": None,
            "sessions": [{"start": session_6am, "duration_minutes": 30, "done": False}],
        },
    )
    assert evaluate_alert_rules(f_paused_due, now=fixed_now) == []

    # 9g. Heavy-rain blocked day -> does NOT raise session_due
    f_rain_blocked_due = _base_facts(
        rain_forecast_mm=25.0,
        rain_in_next_hours=0,
        scheduler_decision={
            "blocked": True,
            "block_rule": "rain_heavy",
            "sessions": [{"start": session_6am, "duration_minutes": 30, "done": False}],
        },
    )
    assert [a["alert_type"] for a in evaluate_alert_rules(f_rain_blocked_due, now=fixed_now)] == ["heavy_rain"]

    # 10. Consistency check across every made-up facts case:
    # If build_explanation(facts) gives action == "wait" because of heavy rain or 6h pause,
    # no very_dry alert may be raised.
    all_cases = [
        f_dry,
        f_stale_h,
        f_stale_d,
        f_never,
        f_rain_today,
        f_rain_tmrw,
        f_rainfed,
        f_manual_stale,
        f_manual_none,
        f_paused,
        f_under_rain,
        f_dry_heavy_rain,
        f_dry_mod_rain,
        f_dry_rain_24_48,
    ]
    for idx, case_facts in enumerate(all_cases):
        expl = build_explanation(case_facts)
        block_rule = (case_facts.get("scheduler_decision") or {}).get("block_rule")
        is_wait_for_rain_or_pause = (
            expl.get("action") == "wait"
            and (
                block_rule in ("rain_heavy", "pause")
                or case_facts.get("pause_active")
                or "heavy rain" in expl.get("headline", "").lower()
            )
        )
        if is_wait_for_rain_or_pause:
            case_types = [a["alert_type"] for a in evaluate_alert_rules(case_facts)]
            assert "very_dry" not in case_types, (
                f"Case {idx}: explanation is wait (rain/pause) but very_dry was raised: {case_types}"
            )

    print("  All pure rule, sentence & consistency checks passed.")


def run_db_tests() -> int:
    print("\n=== DATABASE RECONCILIATION TESTS ===")
    db_init = SessionLocal()
    counts_start = count_rows(db_init)
    db_init.close()
    print_counts("ROW COUNTS AT START (baseline)", counts_start)

    conn = engine.connect()
    trans = conn.begin()
    if not conn.in_transaction() or not trans.is_active:
        conn.close()
        print("FAILED: database connection is not inside an active rollback transaction.")
        return 1

    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    exit_code = 0

    def _forbidden_weather(*args, **kwargs):
        raise AssertionError("fetch_field_weather must NEVER be called by sync_alerts_for_field")

    try:
        farmer = models.Farmer(
            farmer_id="test_alerts_farmer",
            name="Alerts Test Farmer",
            phone="9999999995",
            village="Test Village",
        )
        db.add(farmer)
        db.flush()

        sowing = (datetime.now(timezone.utc) - timedelta(days=35)).date()
        field = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Alert Test Field",
            latitude=17.385,
            longitude=78.4867,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            sowing_date=sowing,
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="test-alert-dev-001",
        )
        db.add(field)
        db.flush()

        now_utc = datetime.now(timezone.utc)
        # Fresh dry reading -> should trigger very_dry
        reading = models.SensorReading(
            time=now_utc - timedelta(minutes=15),
            device_id=field.device_id,
            field_id=field.id,
            raw_value=20,
            moisture_percent=20.0,
            source="sensor",
        )
        db.add(reading)
        db.commit()

        with patch("services.weather.fetch_field_weather", side_effect=_forbidden_weather):
            # 1. First sync -> creates very_dry
            res1 = sync_alerts_for_field(db, field)
            assert res1["created"] == ["very_dry"] and res1["resolved"] == [], f"Unexpected res1: {res1}"
            rows1 = db.query(models.Alert).filter(models.Alert.field_id == field.id).all()
            assert len(rows1) == 1
            assert rows1[0].params is not None and rows1[0].params["moisture"] == 20
            first_created_at = rows1[0].created_at

            # 2. Second sync with same condition -> no duplicate, created_at untouched
            res2 = sync_alerts_for_field(db, field)
            assert res2["created"] == [] and res2["resolved"] == [], f"Unexpected res2: {res2}"
            rows2 = db.query(models.Alert).filter(models.Alert.field_id == field.id).all()
            assert len(rows2) == 1
            assert rows2[0].created_at == first_created_at
            print("  PASSED: running sync twice creates no duplicates and preserves created_at.")

            # 3. Condition clears (add wet reading) -> resolves row and sets resolved_at
            wet_reading = models.SensorReading(
                time=now_utc - timedelta(minutes=2),
                device_id=field.device_id,
                field_id=field.id,
                raw_value=75,
                moisture_percent=75.0,
                source="sensor",
            )
            db.add(wet_reading)
            db.commit()

            res3 = sync_alerts_for_field(db, field)
            assert res3["resolved"] == ["very_dry"] and res3["created"] == [], f"Unexpected res3: {res3}"
            db.refresh(rows2[0])
            assert rows2[0].status == "resolved"
            assert rows2[0].resolved_at is not None
            print("  PASSED: cleared condition resolves alert and sets resolved_at.")

            # 4. Condition returns (add dry reading) -> creates a NEW row (total 2 rows)
            dry_reading2 = models.SensorReading(
                time=now_utc - timedelta(minutes=1),
                device_id=field.device_id,
                field_id=field.id,
                raw_value=18,
                moisture_percent=18.0,
                source="sensor",
            )
            db.add(dry_reading2)
            db.commit()

            res4 = sync_alerts_for_field(db, field)
            assert res4["created"] == ["very_dry"] and res4["resolved"] == [], f"Unexpected res4: {res4}"
            rows4 = (
                db.query(models.Alert)
                .filter(models.Alert.field_id == field.id)
                .order_by(models.Alert.id.asc())
                .all()
            )
            assert len(rows4) == 2
            assert rows4[0].status == "resolved"
            assert rows4[1].status == "active"
            assert rows4[1].params is not None and rows4[1].params["moisture"] == 18

            # 4b. Refreshing existing active alert keeps message, action, and params frozen together
            orig_message = rows4[1].message
            orig_action = rows4[1].action
            orig_params = dict(rows4[1].params)
            drier_reading = models.SensorReading(
                time=now_utc - timedelta(seconds=30),
                device_id=field.device_id,
                field_id=field.id,
                raw_value=14,
                moisture_percent=14.0,
                source="sensor",
            )
            db.add(drier_reading)
            db.commit()
            res4b = sync_alerts_for_field(db, field)
            assert res4b["created"] == [] and res4b["resolved"] == [], f"Unexpected res4b: {res4b}"
            db.refresh(rows4[1])
            assert rows4[1].message == orig_message
            assert rows4[1].action == orig_action
            assert rows4[1].params == orig_params and rows4[1].params["moisture"] == 18
            print("  PASSED: refreshing active alert keeps message, action, and params frozen.")
            print("  PASSED: returning condition creates a new active row.")

            # 5. Heavy rain arrives while very_dry is active -> resolves very_dry and creates heavy_rain
            snap = models.ForecastSnapshot(
                field_id=field.id,
                daily_summary=[{"date": now_utc.strftime("%Y-%m-%d"), "total_rain_mm": 25.0, "rain_expected": True}],
            )
            db.add(snap)
            db.commit()

            res5 = sync_alerts_for_field(db, field)
            assert res5["created"] == ["heavy_rain"] and res5["resolved"] == ["very_dry"], (
                f"Expected created=['heavy_rain'], resolved=['very_dry'], got {res5}"
            )
            # Re-sync produces no duplicates
            res5_again = sync_alerts_for_field(db, field)
            assert res5_again["created"] == [] and res5_again["resolved"] == []
            rows5 = (
                db.query(models.Alert)
                .filter(models.Alert.field_id == field.id)
                .order_by(models.Alert.id.asc())
                .all()
            )
            assert len(rows5) == 3
            assert rows5[1].alert_type == "very_dry" and rows5[1].status == "resolved" and rows5[1].resolved_at is not None
            assert rows5[2].alert_type == "heavy_rain" and rows5[2].status == "active"
            print("  PASSED: heavy rain resolves active very_dry, creates heavy_rain, no duplicates.")

            # 6. Failing DB step during sync does not crash and leaves session usable
            def _failing_commit():
                db.execute(
                    text(
                        "INSERT INTO fields (farmer_id, crop, area, area_unit, soil_type, water_source, irrigation_method) "
                        "VALUES (NULL, 'Wheat', 1.0, 'acres', 'Loamy', 'Borewell', 'Drip')"
                    )
                )

            # Clear heavy_rain forecast so next sync attempts to resolve heavy_rain and commit
            snap_clear = models.ForecastSnapshot(
                field_id=field.id,
                fetched_at=now_utc + timedelta(seconds=10),
                daily_summary=[{"date": now_utc.strftime("%Y-%m-%d"), "total_rain_mm": 0.0, "rain_expected": False}],
            )
            db.add(snap_clear)
            db.commit()

            with patch.object(db, "commit", side_effect=_failing_commit):
                res_err = sync_alerts_for_field(db, field)
            assert res_err.get("error") is True
            # Verify session is still usable
            check_field = db.query(models.Field).filter(models.Field.id == field.id).first()
            assert check_field is not None and check_field.id == field.id
            print("  PASSED: failing DB step rolled back cleanly and session stayed usable.")

            # 7. session_due lifecycle: two sessions in one day (6:00 AM and 6:00 PM)
            ist = ZoneInfo("Asia/Kolkata")
            t_550am = datetime(2026, 12, 3, 5, 50, 0, tzinfo=ist)
            t_605am = datetime(2026, 12, 3, 6, 5, 0, tzinfo=ist)
            t_555am = datetime(2026, 12, 3, 5, 55, 0, tzinfo=ist)
            t_550pm = datetime(2026, 12, 3, 17, 50, 0, tzinfo=ist)

            # Set wet soil so very_dry does not interfere; save a 90-minute pending recommendation (60m @ 6AM, 30m @ 6PM)
            wet_reading2 = models.SensorReading(
                time=now_utc,
                device_id=field.device_id,
                field_id=field.id,
                raw_value=75,
                moisture_percent=75.0,
                source="sensor",
            )
            rec = models.Recommendation(
                field_id=field.id,
                advice_text="Water Alert Test Field at 6 AM.",
                action="water",
                water_at=datetime(2026, 12, 3, 6, 0, 0, tzinfo=ist).astimezone(timezone.utc),
                duration_minutes=90,
                source="ml",
                status="pending",
                created_at=t_550am.astimezone(timezone.utc) - timedelta(hours=1),
            )
            db.add_all([wet_reading2, rec])
            db.commit()

            # 7a. At 5:50 AM -> creates session_due for 6:00 AM (60 min)
            res_s1 = sync_alerts_for_field(db, field, now=t_550am)
            assert "session_due" in res_s1["created"], f"Expected session_due created, got {res_s1}"
            s1_rows = (
                db.query(models.Alert)
                .filter(models.Alert.field_id == field.id, models.Alert.alert_type == "session_due")
                .order_by(models.Alert.id.asc())
                .all()
            )
            assert len(s1_rows) == 1
            assert s1_rows[0].status == "active"
            assert "6:00 AM" in s1_rows[0].action and "60 minutes" in s1_rows[0].action
            assert s1_rows[0].params == {"field_name": "Alert Test Field", "time": "06:00", "minutes": 60}

            # 7b. At 6:05 AM (time passed) -> resolves first session_due
            res_s1_pass = sync_alerts_for_field(db, field, now=t_605am)
            assert "session_due" in res_s1_pass["resolved"], f"Expected session_due resolved, got {res_s1_pass}"
            db.refresh(s1_rows[0])
            assert s1_rows[0].status == "resolved" and s1_rows[0].resolved_at is not None

            # 7c. Calling again at 5:55 AM does NOT raise the resolved 6:00 AM session a second time
            res_s1_no_repeat = sync_alerts_for_field(db, field, now=t_555am)
            assert "session_due" not in res_s1_no_repeat["created"], (
                f"Resolved session must never raise a second alert: {res_s1_no_repeat}"
            )

            # 7d. At 5:50 PM (10 min before 6:00 PM session) -> creates NEW session_due row (30 min)
            res_s2 = sync_alerts_for_field(db, field, now=t_550pm)
            assert "session_due" in res_s2["created"], f"Expected second session_due created, got {res_s2}"
            s2_rows = (
                db.query(models.Alert)
                .filter(models.Alert.field_id == field.id, models.Alert.alert_type == "session_due")
                .order_by(models.Alert.id.asc())
                .all()
            )
            assert len(s2_rows) == 2
            assert s2_rows[0].status == "resolved"
            assert s2_rows[1].status == "active"
            assert "6:00 PM" in s2_rows[1].action and "30 minutes" in s2_rows[1].action
            assert s2_rows[1].params == {"field_name": "Alert Test Field", "time": "18:00", "minutes": 30}
            print("  PASSED: two sessions in one day create two separate alerts, resolved session never repeats.")

    finally:
        db.close()
        trans.rollback()
        conn.close()

    db_final = SessionLocal()
    try:
        counts_end = count_rows(db_final)
        print_counts("ROW COUNTS AT END (fresh session after rollback)", counts_end)
        diffs = {
            name: counts_end[name] - counts_start[name]
            for name, _ in ALL_TABLES
            if counts_end[name] != counts_start[name]
        }
        if diffs:
            print(f"\nFAILED: table counts changed: {diffs}")
            return 1
        print("\nAll 9 table counts match baseline (0 changes).")
    finally:
        db_final.close()

    return exit_code


def main() -> int:
    run_pure_rule_tests()
    return run_db_tests()


if __name__ == "__main__":
    sys.exit(main())
