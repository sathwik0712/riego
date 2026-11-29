"""
Reproduces and verifies PendingRollbackError fixes when ensure_recommendation
fails with a database error in:
- GET /fields/{id}/recommendation (recommendations.py)
- GET /plan/today (ml/scheduler.py -> build_farmer_plan)
- POST /fields/{id}/manual-reading (routers/fields.py)

Safety:
- Runs inside an outer connection transaction with savepoints (join_transaction_mode="create_savepoint")
  that is rolled back at the end.
- Patches services.weather.fetch_field_weather with fixed fake data (0 real weather calls).
- Compares all 8 table counts on a fresh SessionLocal() at start and end; prints FAILED if any differ.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_rollback_fix.py
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models
from database import SessionLocal, engine, get_db
from main import app
from routers.auth import get_current_farmer

ALL_TABLES = [
    ("farmers", models.Farmer),
    ("auth_tokens", models.AuthToken),
    ("fields", models.Field),
    ("sensor_readings", models.SensorReading),
    ("weather_readings", models.WeatherReading),
    ("forecast_snapshots", models.ForecastSnapshot),
    ("recommendations", models.Recommendation),
    ("irrigation_logs", models.IrrigationLog),
]


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict) -> None:
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


def fake_fetch_field_weather(db: Session, field: models.Field) -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    return {
        "available": True,
        "current": {
            "temperature_c": 29.0,
            "humidity_percent": 55.0,
            "wind_speed_ms": 2.0,
            "rain_mm_last_hour": 0.0,
            "is_raining": False,
            "description": "clear sky",
            "fetched_at": now_iso,
        },
        "forecast": [
            {
                "date": today,
                "temp_min_c": 21.0,
                "temp_max_c": 31.0,
                "avg_humidity_percent": 55.0,
                "total_rain_mm": 0.0,
                "max_rain_chance_percent": 10.0,
                "rain_expected": False,
            },
            {
                "date": tomorrow,
                "temp_min_c": 22.0,
                "temp_max_c": 32.0,
                "avg_humidity_percent": 50.0,
                "total_rain_mm": 0.0,
                "max_rain_chance_percent": 10.0,
                "rain_expected": False,
            },
        ],
    }


def failing_ensure_recommendation(db: Session, field_id: int) -> dict:
    """Runs a real failing SQL statement on the request's session to trigger PendingRollbackError."""
    db.execute(
        text(
            "INSERT INTO fields (farmer_id, crop, area, area_unit, soil_type, water_source, irrigation_method) "
            "VALUES (NULL, 'Wheat', 1.0, 'acres', 'Loamy', 'Borewell', 'Drip')"
        )
    )
    return {"result": "error"}


def main() -> int:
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

    try:
        farmer = models.Farmer(
            farmer_id="test_rollback_farmer",
            name="Rollback Test Farmer",
            phone="9999999991",
            village="Test Village",
        )
        db.add(farmer)
        db.flush()

        sowing = (datetime.now(timezone.utc) - timedelta(days=35)).date()
        field1 = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Rollback Field 1",
            latitude=17.385,
            longitude=78.4867,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            sowing_date=sowing,
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=False,
        )
        field2 = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Rollback Field 2",
            latitude=17.385,
            longitude=78.4867,
            area=1.5,
            area_unit="acres",
            crop="Wheat",
            sowing_date=sowing,
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=False,
        )
        db.add_all([field1, field2])
        db.flush()

        now_utc = datetime.now(timezone.utc)
        reading1 = models.SensorReading(
            time=now_utc - timedelta(minutes=30),
            device_id=f"manual-{field1.id}",
            field_id=field1.id,
            raw_value=20.0,
            moisture_percent=20.0,
            source="manual",
        )
        reading2 = models.SensorReading(
            time=now_utc - timedelta(minutes=25),
            device_id=f"manual-{field2.id}",
            field_id=field2.id,
            raw_value=22.0,
            moisture_percent=22.0,
            source="manual",
        )
        db.add_all([reading1, reading2])
        db.commit()
        field1_id = field1.id
        field2_id = field2.id

        def override_get_db():
            yield db

        def override_get_current_farmer():
            return farmer

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_farmer] = override_get_current_farmer

        client = TestClient(app, raise_server_exceptions=False)

        with patch("services.weather.fetch_field_weather", side_effect=fake_fetch_field_weather):
            # 1. GET /fields/{id}/recommendation
            with patch(
                "routers.recommendations.ensure_recommendation",
                side_effect=failing_ensure_recommendation,
            ):
                resp_rec = client.get(f"/fields/{field1_id}/recommendation")
            print(f"\n[GET /fields/{field1_id}/recommendation] status = {resp_rec.status_code}")
            if resp_rec.status_code == 200:
                body = resp_rec.json()
                print(f"  action={body.get('action')}, advice_text={body.get('advice_text')!r}")
                assert body.get("field_id") == field1_id
                assert body.get("advice_text"), "Expected non-empty advice_text"
            else:
                print(f"  body = {resp_rec.text[:200]}")
                exit_code = 1
                db.rollback()

            # 2. GET /plan/today with ensure_recommendation failing for field1 only
            from services.auto_recommend import ensure_recommendation as real_ensure

            def fail_only_field1(sess: Session, fid: int) -> dict:
                if fid == field1_id:
                    return failing_ensure_recommendation(sess, fid)
                return real_ensure(sess, fid)

            with patch(
                "services.auto_recommend.ensure_recommendation",
                side_effect=fail_only_field1,
            ):
                resp_plan = client.get("/plan/today")
            print(f"\n[GET /plan/today (fail on field {field1_id})] status = {resp_plan.status_code}")
            if resp_plan.status_code == 200:
                plan_body = resp_plan.json()
                slots = plan_body if isinstance(plan_body, list) else plan_body.get("slots", [])
                slot_field_ids = {s.get("field_id") for s in slots}
                print(f"  slots={len(slots)}, field_ids={sorted(slot_field_ids)}")
                if field1_id not in slot_field_ids or field2_id not in slot_field_ids:
                    print(f"  FAILED: expected both {field1_id} and {field2_id} in plan, got {slot_field_ids}")
                    exit_code = 1
            else:
                print(f"  body = {resp_plan.text[:200]}")
                exit_code = 1
                db.rollback()

            # 3. POST /fields/{id}/manual-reading with ensure_recommendation failing
            with patch(
                "services.auto_recommend.ensure_recommendation",
                side_effect=failing_ensure_recommendation,
            ):
                resp_manual = client.post(
                    f"/fields/{field1_id}/manual-reading",
                    json={"moisture_percent": 34.0},
                )
            print(f"\n[POST /fields/{field1_id}/manual-reading] status = {resp_manual.status_code}")
            if resp_manual.status_code in (200, 201):
                try:
                    # Query on the SAME session without manual rollback to verify session is healthy
                    saved_reading = (
                        db.query(models.SensorReading)
                        .filter(
                            models.SensorReading.field_id == field1_id,
                            models.SensorReading.moisture_percent == 34.0,
                        )
                        .first()
                    )
                    print(f"  manual reading saved & session healthy: {saved_reading is not None}")
                    if saved_reading is None:
                        exit_code = 1
                except Exception as exc:
                    print(f"  FAILED: session broken after manual-reading: {type(exc).__name__}")
                    db.rollback()
                    exit_code = 1
            else:
                print(f"  body = {resp_manual.text[:200]}")
                exit_code = 1
    finally:
        app.dependency_overrides.clear()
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
        print("\nAll 8 table counts match baseline (0 changes).")
    finally:
        db_final.close()

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
