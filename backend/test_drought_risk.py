"""Tests for the ML + rule-based drought_risk early-warning alert type.

Uses a rolled-back savepoint transaction, patches weather/ML/push calls, and
verifies all 10 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_drought_risk.py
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
from ml.predict import get_decision_threshold  # noqa: E402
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
    thresh = get_decision_threshold()
    facts = {
        "field_name": "South Plot",
        "crop": "Wheat",
        "crop_stage": "Vegetative",  # dry_limit 50.0, upper_limit 70.0
        "irrigation_type": "sensor",
        "has_sensor": True,
        "soil_moisture_percent": 56.0,
        "reading_age_hours": 0.5,
        "dry_limit_percent": 50.0,
        "upper_limit_percent": 70.0,
        "moisture_gap": 6.0,
        "moisture_drop_6h": 5.0,
        "rain_forecast_mm": 0.0,
        "rain_in_next_hours": None,
        "last_watering": 30.0,
        "pause_active": False,
        "model_answer": {
            "irrigate": True,
            "probability": round(thresh + 0.05, 4),
            "duration_minutes": 40,
        },
        "scheduler_decision": {"blocked": True, "block_rule": "model_no_need", "sessions": []},
        "rain_last_24h_mm": 0.0,
        "has_real_watering_24h": False,
        "farmer_watering_minutes_24h": 0,
        "farmer_watering_sessions_24h": 0,
    }
    facts.update(overrides)
    return facts


def run_pure_rule_tests() -> None:
    print("\n--- 1. Pure evaluate_alert_rules tests for drought_risk ---")
    thresh = get_decision_threshold()

    # 1. Fires when all conditions hold
    res = evaluate_alert_rules(_base_facts())
    dr = [a for a in res if a["alert_type"] == "drought_risk"]
    assert len(dr) == 1, f"Expected 1 drought_risk alert, got {dr}"
    assert dr[0]["severity"] == "warning"
    assert dr[0]["params"] == {
        "moisture": 56,
        "dry_limit": 50,
        "drop_6h": 5,
        "duration_minutes": 40,
    }
    assert dr[0]["message"] == "Drought risk on South Plot: soil moisture is 56% and falling toward 50."
    assert dr[0]["action"] == "Plan to water for about 40 minutes soon."
    print("  PASSED: drought_risk fires when all conditions hold.")

    # Action without duration
    res_nodur = evaluate_alert_rules(_base_facts(
        model_answer={"irrigate": True, "probability": thresh + 0.05, "duration_minutes": None}
    ))
    dr_nodur = [a for a in res_nodur if a["alert_type"] == "drought_risk"]
    assert len(dr_nodur) == 1
    assert dr_nodur[0]["action"] == "Plan to water soon."
    print("  PASSED: drought_risk action falls back cleanly when duration_minutes is None.")

    # 2. No fire when model says no
    res_no = evaluate_alert_rules(_base_facts(
        model_answer={"irrigate": False, "probability": 0.90, "duration_minutes": 30}
    ))
    assert [a for a in res_no if a["alert_type"] == "drought_risk"] == []
    print("  PASSED: no fire when model irrigate=False.")

    # 3. No fire when probability is below threshold
    res_lowp = evaluate_alert_rules(_base_facts(
        model_answer={"irrigate": True, "probability": max(0.0, thresh - 0.05), "duration_minutes": 30}
    ))
    assert [a for a in res_lowp if a["alert_type"] == "drought_risk"] == []
    print("  PASSED: no fire when probability is below threshold.")

    # 4. No fire when model_answer is None
    res_none = evaluate_alert_rules(_base_facts(model_answer=None))
    assert [a for a in res_none if a["alert_type"] == "drought_risk"] == []
    print("  PASSED: no fire and no error when model_answer is None.")

    # 5. No fire when moisture > 10 points above limit
    res_far = evaluate_alert_rules(_base_facts(soil_moisture_percent=62.0, moisture_gap=12.0))
    assert [a for a in res_far if a["alert_type"] == "drought_risk"] == []
    print("  PASSED: no fire when moisture is > 10 points above dry_limit.")

    # 6. No fire when not falling (drop_6h < 3 or None)
    res_flat = evaluate_alert_rules(_base_facts(moisture_drop_6h=2.0))
    assert [a for a in res_flat if a["alert_type"] == "drought_risk"] == []
    res_notrend = evaluate_alert_rules(_base_facts(moisture_drop_6h=None))
    assert [a for a in res_notrend if a["alert_type"] == "drought_risk"] == []
    print("  PASSED: no fire when moisture is not falling by >= 3 points.")

    # 7. No fire when already very_dry (and very_dry alone is created)
    res_vd = evaluate_alert_rules(_base_facts(soil_moisture_percent=45.0, moisture_gap=-5.0))
    types_vd = [a["alert_type"] for a in res_vd]
    assert "very_dry" in types_vd and "drought_risk" not in types_vd, f"Expected very_dry only, got {types_vd}"
    print("  PASSED: no fire when already very_dry (only very_dry wanted).")

    # 8. No fire for rain-fed, no-sensor, paused, or heavy rain
    assert [a for a in evaluate_alert_rules(_base_facts(irrigation_type="rain-fed", has_sensor=False)) if a["alert_type"] == "drought_risk"] == []
    assert [a for a in evaluate_alert_rules(_base_facts(irrigation_type="manual", has_sensor=False)) if a["alert_type"] == "drought_risk"] == []
    assert [a for a in evaluate_alert_rules(_base_facts(pause_active=True)) if a["alert_type"] == "drought_risk"] == []
    assert [a for a in evaluate_alert_rules(_base_facts(rain_forecast_mm=25.0)) if a["alert_type"] == "drought_risk"] == []
    print("  PASSED: no fire for rain-fed, no-sensor, paused, or heavy rain.")

    # 9. Push templates exist in en, hi, kn
    assert "drought_risk" in PUSH_TEMPLATES
    for lang in ("en", "hi", "kn"):
        assert lang in PUSH_TEMPLATES["drought_risk"]
        assert "Riego" in PUSH_TEMPLATES["drought_risk"][lang]
    print("  PASSED: Push templates for drought_risk exist in en, hi, and kn.")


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
        thresh = get_decision_threshold()

        farmer = models.Farmer(farmer_id="f_dr_1", name="Test Farmer", phone="9999000222", village="Test Village")
        db.add(farmer)
        db.flush()

        sowing = (now_utc - timedelta(days=35)).date()
        field = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Hill Plot",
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
            device_id="DEV-DR-01",
        )
        db.add(field)
        db.flush()

        def _fake_facts(moisture: float, irrigate: bool = True):
            return {
                "field_name": "Hill Plot",
                "crop": "Wheat",
                "crop_stage": "Vegetative",
                "irrigation_type": "sensor",
                "has_sensor": True,
                "soil_moisture_percent": moisture,
                "reading_age_hours": 0.5,
                "dry_limit_percent": 50.0,
                "moisture_gap": moisture - 50.0,
                "rain_forecast_mm": 0.0,
                "rain_in_next_hours": None,
                "last_watering": 30.0,
                "pause_active": False,
                "model_answer": {
                    "irrigate": irrigate,
                    "probability": round(thresh + 0.05, 4),
                    "duration_minutes": 40,
                },
                "scheduler_decision": {"blocked": True, "block_rule": "model_no_need", "sessions": []},
            }

        # Fewer than 2 readings -> no trend -> no fire
        db.add(models.SensorReading(
            field_id=field.id,
            device_id=field.device_id,
            time=now_utc - timedelta(minutes=20),
            moisture_percent=56.0,
            raw_value=560.0,
            source="sensor",
        ))
        db.flush()

        with patch("services.weather.fetch_field_weather", side_effect=AssertionError("No weather API")), \
             patch("services.alerts.get_field_facts", return_value=_fake_facts(56.0)), \
             patch("services.alerts._dispatch_push_async") as mock_push:
            res_1r = sync_alerts_for_field(db, field, now=now_utc)
            assert "drought_risk" not in res_1r["created"]
            assert mock_push.call_count == 0
        print("  PASSED: fewer than 2 readings does not fire drought_risk.")

        # Second reading only 1 hour apart (< 2h span) -> no trend -> no fire
        db.add(models.SensorReading(
            field_id=field.id,
            device_id=field.device_id,
            time=now_utc - timedelta(hours=1, minutes=20),
            moisture_percent=61.0,
            raw_value=610.0,
            source="sensor",
        ))
        db.flush()

        with patch("services.alerts.get_field_facts", return_value=_fake_facts(56.0)), \
             patch("services.alerts._dispatch_push_async") as mock_push:
            res_short = sync_alerts_for_field(db, field, now=now_utc)
            assert "drought_risk" not in res_short["created"]
            assert mock_push.call_count == 0
        print("  PASSED: readings < 2 hours apart do not fire drought_risk.")

        # Add reading 4 hours ago (62% -> 56% = 6% drop, >= 2h apart) -> fires + 1 push
        db.add(models.SensorReading(
            field_id=field.id,
            device_id=field.device_id,
            time=now_utc - timedelta(hours=4),
            moisture_percent=62.0,
            raw_value=620.0,
            source="sensor",
        ))
        db.flush()

        with patch("services.alerts.get_field_facts", return_value=_fake_facts(56.0)), \
             patch("services.alerts._dispatch_push_async") as mock_push:
            res_create = sync_alerts_for_field(db, field, now=now_utc)
            assert res_create["created"] == ["drought_risk"]
            assert mock_push.call_count == 1
            # Second sync -> no duplicate, no second push
            res_dup = sync_alerts_for_field(db, field, now=now_utc + timedelta(minutes=5))
            assert res_dup["created"] == []
            assert mock_push.call_count == 1
        print("  PASSED: drought_risk fires with >= 2h span, pushes once, no duplicate on second sync.")

        # Soil recovers (moisture 68%, model irrigate=False) -> resolves
        with patch("services.alerts.get_field_facts", return_value=_fake_facts(68.0, irrigate=False)), \
             patch("services.alerts._dispatch_push_async") as mock_push:
            res_recover = sync_alerts_for_field(db, field, now=now_utc + timedelta(minutes=10))
            assert "drought_risk" in res_recover["resolved"]
            assert mock_push.call_count == 0
        print("  PASSED: drought_risk resolves when soil recovers.")

        # Re-trigger drought_risk, then drop below dry_limit -> very_dry replaces drought_risk
        with patch("services.alerts.get_field_facts", return_value=_fake_facts(56.0)), \
             patch("services.alerts._dispatch_push_async"):
            res_re = sync_alerts_for_field(db, field, now=now_utc + timedelta(minutes=15))
            assert res_re["created"] == ["drought_risk"]

        with patch("services.alerts.get_field_facts", return_value=_fake_facts(45.0)), \
             patch("services.alerts._dispatch_push_async") as mock_push:
            res_vd = sync_alerts_for_field(db, field, now=now_utc + timedelta(minutes=20))
            assert "drought_risk" in res_vd["resolved"]
            assert res_vd["created"] == ["very_dry"]
            assert mock_push.call_count == 1
        print("  PASSED: very_dry replaces drought_risk cleanly.")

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
