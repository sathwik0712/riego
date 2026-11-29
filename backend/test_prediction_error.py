"""
Tests error handling in GET /fields/{field_id}/prediction.

Verifies:
1. When predict_for_field raises an unexpected exception:
   - Returns 503 Service Unavailable (was 500 before the fix).
   - Plain message: "Could not make a prediction right now. Try again later."
   - No internal stack trace or farmer details exposed.
2. When predict_for_field triggers a real database error:
   - db.rollback() is invoked so the session remains usable.
   - Subsequent request on the same session succeeds (200).
3. 404 for unknown field or field belonging to another farmer remains intact.
4. Normal prediction still returns status 200 with normal prediction body.
5. All 8 table counts match baseline at start and end on a fresh session.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_prediction_error.py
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
            "temperature_c": 28.5,
            "humidity_percent": 50.0,
            "wind_speed_ms": 2.5,
            "rain_mm_last_hour": 0.0,
            "is_raining": False,
            "description": "clear sky",
            "fetched_at": now_iso,
        },
        "forecast": [
            {
                "date": today,
                "temp_min_c": 20.0,
                "temp_max_c": 30.0,
                "avg_humidity_percent": 50.0,
                "total_rain_mm": 0.0,
                "max_rain_chance_percent": 10.0,
                "rain_expected": False,
            },
            {
                "date": tomorrow,
                "temp_min_c": 21.0,
                "temp_max_c": 31.0,
                "avg_humidity_percent": 48.0,
                "total_rain_mm": 0.0,
                "max_rain_chance_percent": 5.0,
                "rain_expected": False,
            },
        ],
    }


def failing_db_predict(db: Session, field_id: int):
    """Triggers a real database constraint error inside predict_for_field."""
    db.execute(
        text(
            "INSERT INTO fields (farmer_id, crop, area, area_unit, soil_type, water_source, irrigation_method) "
            "VALUES (NULL, 'Wheat', 1.0, 'acres', 'Loamy', 'Borewell', 'Drip')"
        )
    )
    return {"status": "ok"}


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
            farmer_id="test_prediction_farmer",
            name="Prediction Test Farmer",
            phone="9999999993",
            village="Test Village",
        )
        other_farmer = models.Farmer(
            farmer_id="test_prediction_other",
            name="Other Farmer",
            phone="9999999994",
            village="Other Village",
        )
        db.add_all([farmer, other_farmer])
        db.flush()

        sowing = (datetime.now(timezone.utc) - timedelta(days=30)).date()
        my_field = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Prediction Field",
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
        other_field = models.Field(
            farmer_id=other_farmer.farmer_id,
            nickname="Other Field",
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
        db.add_all([my_field, other_field])
        db.flush()

        now_utc = datetime.now(timezone.utc)
        reading = models.SensorReading(
            time=now_utc - timedelta(minutes=20),
            device_id=f"manual-{my_field.id}",
            field_id=my_field.id,
            raw_value=25.0,
            moisture_percent=25.0,
            source="manual",
        )
        db.add(reading)
        db.commit()

        field_id = my_field.id
        other_field_id = other_field.id

        def override_get_db():
            yield db

        def override_get_current_farmer():
            return farmer

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_farmer] = override_get_current_farmer

        client = TestClient(app, raise_server_exceptions=False)

        with patch("services.weather.fetch_field_weather", side_effect=fake_fetch_field_weather):
            print("\n=== TEST 1: predict_for_field raises unexpected exception ===")
            with patch("routers.fields.predict_for_field", side_effect=RuntimeError("Unexpected model failure")):
                resp = client.get(f"/fields/{field_id}/prediction")
            print(f"  status_code = {resp.status_code}")
            print(f"  response body = {resp.json() if resp.headers.get('content-type', '').startswith('application/json') else resp.text}")
            if resp.status_code != 503:
                print(f"  FAILED: expected 503, got {resp.status_code}")
                exit_code = 1
            else:
                expected_msg = "Could not make a prediction right now. Try again later."
                actual_msg = resp.json().get("detail")
                if actual_msg != expected_msg:
                    print(f"  FAILED: expected detail '{expected_msg}', got '{actual_msg}'")
                    exit_code = 1
                else:
                    print("  PASSED: 503 returned with expected plain message.")

            print("\n=== TEST 2: predict_for_field raises database error & verifies session recovery ===")
            with patch("routers.fields.predict_for_field", side_effect=failing_db_predict):
                resp_failing = client.get(f"/fields/{field_id}/prediction")
            print(f"  failing request status_code = {resp_failing.status_code}")
            if resp_failing.status_code != 503:
                print(f"  FAILED: expected 503 on database error, got {resp_failing.status_code}")
                exit_code = 1
            else:
                print("  PASSED: 503 returned on database error.")

            # Following request on the same session must still work (session recovery check)
            resp_followup = client.get(f"/fields/{field_id}")
            print(f"  follow-up request on same session status_code = {resp_followup.status_code}")
            if resp_followup.status_code != 200:
                print(f"  FAILED: expected 200 on follow-up request, got {resp_followup.status_code} ({resp_followup.text})")
                exit_code = 1
            else:
                print("  PASSED: session remains healthy after rollback (200 OK).")

            print("\n=== TEST 3: Unknown field returns 404 ===")
            resp_404 = client.get("/fields/999999/prediction")
            print(f"  unknown field status_code = {resp_404.status_code}")
            if resp_404.status_code != 404:
                print(f"  FAILED: expected 404, got {resp_404.status_code}")
                exit_code = 1
            else:
                print("  PASSED: 404 preserved for unknown field.")

            print("\n=== TEST 4: Another farmer's field returns 404 ===")
            resp_other = client.get(f"/fields/{other_field_id}/prediction")
            print(f"  other farmer field status_code = {resp_other.status_code}")
            if resp_other.status_code != 404:
                print(f"  FAILED: expected 404, got {resp_other.status_code}")
                exit_code = 1
            else:
                print("  PASSED: 404 preserved for other farmer's field.")

            print("\n=== TEST 5: Normal prediction succeeds ===")
            resp_normal = client.get(f"/fields/{field_id}/prediction")
            print(f"  normal prediction status_code = {resp_normal.status_code}")
            if resp_normal.status_code != 200:
                print(f"  FAILED: expected 200, got {resp_normal.status_code} ({resp_normal.text})")
                exit_code = 1
            else:
                data = resp_normal.json()
                print(f"  normal prediction status = {data.get('status')}, crop = {data.get('crop')}")
                print("  PASSED: normal prediction returns 200.")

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
