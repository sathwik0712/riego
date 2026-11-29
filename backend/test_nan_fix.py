"""
Tests NaN, Infinity, and -Infinity rejection across all request schemas in schemas.py.

Safety:
- Uses TestClient with dependency overrides (no new auth_tokens rows).
- Runs inside a rolled-back outer transaction with savepoints.
- Patches services.weather.fetch_field_weather with fixed fake data (0 real weather calls).
- Compares all 8 table counts on a fresh SessionLocal() at start and end; prints FAILED if any differ.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_nan_fix.py
"""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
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
        "forecast": [],
    }


def raw_json_with_token(payload_dict: dict, replace_key: str, raw_token: str) -> str:
    """Serialize payload_dict to JSON, replacing replace_key's placeholder with raw NaN/Infinity/-Infinity."""
    marker = "__RAW_NUM_MARKER__"
    copy_dict = dict(payload_dict)
    copy_dict[replace_key] = marker
    return json.dumps(copy_dict).replace(f'"{marker}"', raw_token)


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
            farmer_id="test_nan_farmer",
            name="NaN Test Farmer",
            phone="9999999992",
            village="Test Village",
        )
        db.add(farmer)
        db.flush()

        field = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="NaN Test Field",
            latitude=17.385,
            longitude=78.4867,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            sowing_date=(datetime.now(timezone.utc) - timedelta(days=30)).date(),
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=False,
        )
        db.add(field)
        db.commit()
        field_id = field.id

        def override_get_db():
            yield db

        def override_get_current_farmer():
            return farmer

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_farmer] = override_get_current_farmer

        client = TestClient(app, raise_server_exceptions=False)
        headers = {"Content-Type": "application/json"}

        base_field = {
            "nickname": "Test Plot",
            "latitude": 17.385,
            "longitude": 78.4867,
            "area": 2.0,
            "area_unit": "acres",
            "crop": "Wheat",
            "soil_type": "Loamy",
            "water_source": "Borewell",
            "irrigation_method": "Drip",
            "pump_flow_rate": 1000.0,
            "pump_hp": 5.0,
            "has_sensor": False,
        }
        base_location = {"latitude": 17.4, "longitude": 78.5}
        base_manual = {"moisture_percent": 42.5}
        base_log = {
            "field_id": field_id,
            "duration_minutes": 30,
            "water_liters": 500.0,
        }

        cases = [
            ("POST /fields", f"/fields", "POST", base_field, "latitude"),
            ("POST /fields", f"/fields", "POST", base_field, "longitude"),
            ("POST /fields", f"/fields", "POST", base_field, "area"),
            ("POST /fields", f"/fields", "POST", base_field, "pump_flow_rate"),
            ("POST /fields", f"/fields", "POST", base_field, "pump_hp"),
            ("PATCH /fields/{id}/location", f"/fields/{field_id}/location", "PATCH", base_location, "latitude"),
            ("PATCH /fields/{id}/location", f"/fields/{field_id}/location", "PATCH", base_location, "longitude"),
            ("POST /fields/{id}/manual-reading", f"/fields/{field_id}/manual-reading", "POST", base_manual, "moisture_percent"),
            ("POST /irrigation-log", "/irrigation-log", "POST", base_log, "water_liters"),
        ]

        with patch("services.weather.fetch_field_weather", side_effect=fake_fetch_field_weather):
            print("\n=== BAD FLOAT VALUES (NaN, Infinity, -Infinity) ===")
            for label, url, method, payload, key in cases:
                statuses = {}
                for bad_tok in ("NaN", "Infinity", "-Infinity"):
                    raw_body = raw_json_with_token(payload, key, bad_tok)
                    resp = client.request(method, url, content=raw_body, headers=headers)
                    statuses[bad_tok] = resp.status_code
                    if resp.status_code != 422:
                        exit_code = 1
                        if resp.status_code >= 500:
                            db.rollback()
                print(
                    f"  {label:<32} {key:<18} -> "
                    f"NaN={statuses['NaN']}, Inf={statuses['Infinity']}, -Inf={statuses['-Infinity']}"
                )

            print("\n=== NORMAL VALID VALUES ===")
            r1 = client.post("/fields", json=base_field)
            r2 = client.patch(f"/fields/{field_id}/location", json=base_location)
            r3 = client.post(f"/fields/{field_id}/manual-reading", json=base_manual)
            r4 = client.post("/irrigation-log", json=base_log)
            for name, r, expected in [
                ("POST /fields", r1, (200, 201)),
                ("PATCH /fields/{id}/location", r2, (200,)),
                ("POST /fields/{id}/manual-reading", r3, (200, 201)),
                ("POST /irrigation-log", r4, (200, 201)),
            ]:
                print(f"  {name:<32} -> {r.status_code}")
                if r.status_code not in expected:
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
