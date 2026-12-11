"""Tests for the rule-based over_watering alert type.

Uses a rolled-back savepoint transaction, patches network/push calls, and
verifies all 10 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_over_watering.py
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models  # noqa: E402
from database import SessionLocal, engine  # noqa: E402
from services.alerts import evaluate_alert_rules, sync_alerts_for_field  # noqa: E402
from services.push import PUSH_TEMPLATES  # noqa: E402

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
    ("push_subscriptions", models.PushSubscription),
]


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict) -> None:
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


def _base_facts(**overrides):
    facts = {
        "field_name": "North Plot",
        "crop": "Wheat",
        "crop_stage": "Vegetative",  # target range (50.0, 70.0)
        "irrigation_type": "sensor",
        "has_sensor": True,
        "soil_moisture_percent": 78.0,
        "reading_age_hours": 0.5,
        "dry_limit_percent": 50.0,
        "upper_limit_percent": 70.0,
        "moisture_gap": 28.0,
        "rain_forecast_mm": 0.0,
        "rain_in_next_hours": None,
        "last_watering": 2.0,
        "pause_active": False,
        "scheduler_decision": {"blocked": True, "block_rule": "model_no_need", "sessions": []},
        "rain_last_24h_mm": 0.0,
        "has_real_watering_24h": True,
        "farmer_watering_minutes_24h": 40,
        "farmer_watering_sessions_24h": 1,
    }
    facts.update(overrides)
    return facts


def run_pure_rule_tests() -> None:
    print("\n--- 1. Pure evaluate_alert_rules tests for over_watering ---")

    # 1. Rule A fires
    res = evaluate_alert_rules(_base_facts())
    ow = [a for a in res if a["alert_type"] == "over_watering"]
    assert len(ow) == 1, f"Expected 1 over_watering alert, got {ow}"
    assert ow[0]["severity"] == "warning"
    assert ow[0]["params"] == {
        "reason": "wet",
        "moisture": 78,
        "upper_limit": 70,
        "minutes_24h": 40,
        "sessions_24h": 1,
    }
    assert ow[0]["message"] == "Too much water on North Plot: soil moisture is 78% (above 70%)."
    assert ow[0]["action"] == "Skip the next watering and let the soil drain."
    print("  PASSED: Rule A fires with reason='wet', severity='warning', and expected message/params.")

    # 2. Rule A does NOT fire after 6 mm rain
    res_rain = evaluate_alert_rules(_base_facts(rain_last_24h_mm=6.0))
    assert [a for a in res_rain if a["alert_type"] == "over_watering"] == []
    print("  PASSED: Rule A does not fire when 24h rain is 6 mm (>= 5 mm).")

    # 3. Rule A does NOT fire with no watering in 24h
    res_nowater = evaluate_alert_rules(_base_facts(has_real_watering_24h=False, farmer_watering_minutes_24h=0, farmer_watering_sessions_24h=0))
    assert [a for a in res_nowater if a["alert_type"] == "over_watering"] == []
    print("  PASSED: Rule A does not fire without watering in last 24h.")

    # 4. Rule A skipped for stale reading and for rain-fed fields
    res_stale = evaluate_alert_rules(_base_facts(reading_age_hours=7.0))
    assert [a for a in res_stale if a["alert_type"] == "over_watering"] == []
    res_rainfed = evaluate_alert_rules(_base_facts(irrigation_type="rain-fed", has_sensor=False, farmer_watering_minutes_24h=150, farmer_watering_sessions_24h=4))
    assert [a for a in res_rainfed if a["alert_type"] == "over_watering"] == []
    print("  PASSED: Rule A skipped for stale reading and rain-fed fields.")

    # 5. Rule B fires on 130 minutes
    res_130 = evaluate_alert_rules(_base_facts(
        soil_moisture_percent=55.0,
        farmer_watering_minutes_24h=130,
        farmer_watering_sessions_24h=2,
    ))
    ow_130 = [a for a in res_130 if a["alert_type"] == "over_watering"]
    assert len(ow_130) == 1
    assert ow_130[0]["params"]["reason"] == "too_much"
    assert ow_130[0]["message"] == "Too much watering on North Plot: 130 minutes in 2 sessions in the last 24 hours."
    print("  PASSED: Rule B fires on 130 minutes with reason='too_much'.")

    # 6. Rule B fires on 3 sessions
    res_3sess = evaluate_alert_rules(_base_facts(
        soil_moisture_percent=55.0,
        farmer_watering_minutes_24h=60,
        farmer_watering_sessions_24h=3,
    ))
    ow_3sess = [a for a in res_3sess if a["alert_type"] == "over_watering"]
    assert len(ow_3sess) == 1
    assert ow_3sess[0]["params"]["reason"] == "too_much"
    assert ow_3sess[0]["params"]["sessions_24h"] == 3
    print("  PASSED: Rule B fires on 3 sessions.")

    # 7. Manual field with Rule B fires
    res_manual = evaluate_alert_rules(_base_facts(
        irrigation_type="manual",
        has_sensor=False,
        soil_moisture_percent=None,
        reading_age_hours=None,
        farmer_watering_minutes_24h=135,
        farmer_watering_sessions_24h=2,
    ))
    ow_manual = [a for a in res_manual if a["alert_type"] == "over_watering"]
    assert len(ow_manual) == 1
    assert ow_manual[0]["params"]["reason"] == "too_much"
    assert ow_manual[0]["params"]["moisture"] is None
    print("  PASSED: Manual field with Rule B fires.")

    # 8. Both rules true -> reason 'wet'
    res_both = evaluate_alert_rules(_base_facts(
        soil_moisture_percent=80.0,
        farmer_watering_minutes_24h=140,
        farmer_watering_sessions_24h=3,
    ))
    ow_both = [a for a in res_both if a["alert_type"] == "over_watering"]
    assert len(ow_both) == 1
    assert ow_both[0]["params"]["reason"] == "wet"
    print("  PASSED: When both rules are true, reason is 'wet'.")

    # 9. Push templates exist in en, hi, kn
    assert "over_watering" in PUSH_TEMPLATES
    for lang in ("en", "hi", "kn"):
        assert lang in PUSH_TEMPLATES["over_watering"]
        assert "Riego" in PUSH_TEMPLATES["over_watering"][lang]
    print("  PASSED: Push templates for over_watering exist in en, hi, and kn.")


def main() -> int:
    db_init = SessionLocal()
    counts_start = count_rows(db_init)
    db_init.close()
    print_counts("ROW COUNTS AT START (baseline)", counts_start)

    run_pure_rule_tests()

    conn = engine.connect()
    trans = conn.begin()
    if not conn.in_transaction() or not trans.is_active:
        conn.close()
        print("FAILED: database connection is not inside an active rollback transaction.")
        return 1

    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    try:
        print("\n--- 2. Database sync_alerts_for_field tests (rolled-back) ---")
        now_utc = datetime.now(timezone.utc)

        farmer = models.Farmer(farmer_id="f_ow_1", name="Test Farmer", phone="9999000111", village="Test Village")
        db.add(farmer)
        db.flush()

        # Sensor field (Wheat, Vegetative -> upper_limit 70%)
        sowing = (now_utc - timedelta(days=35)).date()
        sensor_field = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Canal Plot",
            latitude=12.97,
            longitude=77.59,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            sowing_date=sowing,
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="DEV-OW-01",
        )
        manual_field = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Manual Plot",
            latitude=12.97,
            longitude=77.59,
            area=1.5,
            area_unit="acres",
            crop="Wheat",
            sowing_date=sowing,
            soil_type="Loamy",
            water_source="Pump",
            irrigation_method="Sprinkler",
            has_sensor=False,
        )
        db.add_all([sensor_field, manual_field])
        db.flush()

        # Ignore sensor_detected logs for Rule B: 3 sensor_detected logs of 50 min each (150 min)
        for idx in range(3):
            db.add(models.IrrigationLog(
                field_id=manual_field.id,
                started_at=now_utc - timedelta(hours=idx + 2),
                irrigated_at=now_utc - timedelta(hours=idx + 2),
                duration_minutes=50,
                source="auto",
                event_source="sensor_detected",
            ))
        db.flush()

        with patch("services.weather.fetch_field_weather", side_effect=AssertionError("No weather API")), \
             patch("services.alerts._dispatch_push_async") as mock_push:
            res_ignored = sync_alerts_for_field(db, manual_field, now=now_utc)
            assert "over_watering" not in res_ignored["created"], f"sensor_detected should be ignored: {res_ignored}"
            assert mock_push.call_count == 0
        print("  PASSED: Rule B ignores sensor_detected logs in DB.")

        # Add farmer logs to trigger Rule B on manual field (2 sessions x 65 min = 130 min)
        db.add(models.IrrigationLog(
            field_id=manual_field.id,
            started_at=now_utc - timedelta(hours=1),
            irrigated_at=now_utc - timedelta(hours=1),
            duration_minutes=65,
            source="farmer",
            event_source="farmer_tap",
        ))
        db.add(models.IrrigationLog(
            field_id=manual_field.id,
            started_at=now_utc - timedelta(hours=4),
            irrigated_at=now_utc - timedelta(hours=4),
            duration_minutes=65,
            source="farmer",
            event_source="manual_entry",
        ))
        db.flush()

        with patch("services.alerts._dispatch_push_async") as mock_push:
            res_manual_create = sync_alerts_for_field(db, manual_field, now=now_utc)
            assert "over_watering" in res_manual_create["created"]
            assert mock_push.call_count == 1
            # Second sync: no duplicate, no second push
            res_manual_dup = sync_alerts_for_field(db, manual_field, now=now_utc + timedelta(minutes=5))
            assert "over_watering" not in res_manual_dup["created"]
            assert mock_push.call_count == 1
        print("  PASSED: Manual field Rule B creates 1 alert + 1 push, no duplicate on second sync.")

        # Clear manual_field logs -> resolves on next sync
        db.query(models.IrrigationLog).filter(models.IrrigationLog.field_id == manual_field.id).delete()
        db.flush()
        with patch("services.alerts._dispatch_push_async") as mock_push:
            res_manual_resolve = sync_alerts_for_field(db, manual_field, now=now_utc + timedelta(minutes=10))
            assert "over_watering" in res_manual_resolve["resolved"]
            assert mock_push.call_count == 0
        print("  PASSED: over_watering resolves when conditions clear.")

        # Sensor field Rule A in DB: reading 78%, 1 farmer watering, low rain (2 mm < 5 mm)
        db.add(models.SensorReading(
            field_id=sensor_field.id,
            device_id=sensor_field.device_id,
            time=now_utc - timedelta(minutes=20),
            moisture_percent=78.0,
            raw_value=780.0,
            source="sensor",
        ))
        db.add(models.IrrigationLog(
            field_id=sensor_field.id,
            started_at=now_utc - timedelta(hours=3),
            irrigated_at=now_utc - timedelta(hours=3),
            duration_minutes=30,
            source="farmer",
            event_source="farmer_tap",
        ))
        db.add(models.WeatherReading(
            field_id=sensor_field.id,
            recorded_at=now_utc - timedelta(hours=2),
            temperature_c=28.0,
            humidity_percent=65.0,
            wind_speed_ms=2.0,
            rain_mm_last_hour=2.0,
            is_raining=True,
        ))
        db.flush()

        with patch("services.alerts._dispatch_push_async") as mock_push:
            res_sensor_create = sync_alerts_for_field(db, sensor_field, now=now_utc)
            assert "over_watering" in res_sensor_create["created"]
            assert mock_push.call_count == 1
        print("  PASSED: Sensor field Rule A creates over_watering alert + 1 push.")

        # Add 4 mm more rain (total 6 mm >= 5 mm) -> resolves on next sync
        db.add(models.WeatherReading(
            field_id=sensor_field.id,
            recorded_at=now_utc - timedelta(hours=1),
            temperature_c=26.0,
            humidity_percent=80.0,
            wind_speed_ms=2.5,
            rain_mm_last_hour=4.0,
            is_raining=True,
        ))
        db.flush()
        with patch("services.alerts._dispatch_push_async"):
            res_sensor_resolve = sync_alerts_for_field(db, sensor_field, now=now_utc + timedelta(minutes=5))
            assert "over_watering" in res_sensor_resolve["resolved"]
        print("  PASSED: Sensor field Rule A resolves when 24h rain reaches 6 mm.")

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
        print("\nAll 10 table counts match baseline (0 changes).")
    finally:
        db_final.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
