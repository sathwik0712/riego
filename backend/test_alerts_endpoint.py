"""Tests for alerts API endpoints (GET /alerts, POST /alerts/{id}/read, POST /alerts/read-all).

Uses TestClient with dependency overrides (no auth_tokens rows) inside a
rolled-back savepoint transaction, and verifies all 9 table counts on a fresh
SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_alerts_endpoint.py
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
    ("alerts", models.Alert),
]


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict) -> None:
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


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

    def _forbidden_weather(*args, **kwargs):
        raise AssertionError("fetch_field_weather must never be called by alerts endpoints")

    try:
        farmer1 = models.Farmer(
            farmer_id="test_ep_alerts_f1",
            name="Alerts Endpoint Farmer 1",
            phone="9999999997",
            village="Village 1",
        )
        farmer2 = models.Farmer(
            farmer_id="test_ep_alerts_f2",
            name="Alerts Endpoint Farmer 2",
            phone="9999999998",
            village="Village 2",
        )
        empty_farmer = models.Farmer(
            farmer_id="test_ep_alerts_empty",
            name="Alerts Empty Farmer",
            phone="9999999999",
            village="Village 3",
        )
        db.add_all([farmer1, farmer2, empty_farmer])
        db.flush()

        field1 = models.Field(
            farmer_id=farmer1.farmer_id,
            nickname="North Plot",
            latitude=17.385,
            longitude=78.4867,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="test-ep-dev-1",
        )
        field2 = models.Field(
            farmer_id=farmer2.farmer_id,
            nickname="Other Plot",
            latitude=17.390,
            longitude=78.490,
            area=1.5,
            area_unit="acres",
            crop="Rice",
            soil_type="Clay",
            water_source="Canal",
            irrigation_method="Flood",
            has_sensor=False,
        )
        db.add_all([field1, field2])
        db.flush()

        now_utc = datetime.now(timezone.utc)

        # farmer1 alerts:
        # 1) active older
        a_active_old = models.Alert(
            farmer_id=farmer1.farmer_id,
            field_id=field1.id,
            alert_type="sensor_offline",
            severity="warning",
            message="No update from the field sensor for 10 hours.",
            action="Check the sensor and add a soil reading yourself.",
            params={"age_value": 10, "age_unit": "hour"},
            status="active",
            created_at=now_utc - timedelta(hours=3),
        )
        # 2) active newer
        a_active_new = models.Alert(
            farmer_id=farmer1.farmer_id,
            field_id=field1.id,
            alert_type="very_dry",
            severity="critical",
            message="Soil moisture is 20% and needs at least 50%.",
            action="Water this field soon so the crop stays healthy.",
            params={"moisture": 20, "dry_limit": 50},
            status="active",
            created_at=now_utc - timedelta(hours=1),
        )
        # 3) resolved 2 days ago (within 7 days -> included after active)
        a_resolved_recent = models.Alert(
            farmer_id=farmer1.farmer_id,
            field_id=field1.id,
            alert_type="heavy_rain",
            severity="info",
            message="25 mm of rain is expected today.",
            action="Heavy rain is expected in the next 2 days.",
            status="resolved",
            created_at=now_utc - timedelta(days=2, hours=1),
            resolved_at=now_utc - timedelta(days=2),
        )
        # 4) resolved 10 days ago (older than 7 days -> excluded)
        a_resolved_old = models.Alert(
            farmer_id=farmer1.farmer_id,
            field_id=field1.id,
            alert_type="very_dry",
            severity="critical",
            message="Soil moisture is 18% and needs at least 50%.",
            action="Water this field soon so the crop stays healthy.",
            status="resolved",
            created_at=now_utc - timedelta(days=10, hours=2),
            resolved_at=now_utc - timedelta(days=10),
        )
        # 5) farmer2 alert (must never leak to farmer1)
        a_other = models.Alert(
            farmer_id=farmer2.farmer_id,
            field_id=field2.id,
            alert_type="heavy_rain",
            severity="info",
            message="30 mm of rain is expected tomorrow.",
            action="Heavy rain is expected in the next 2 days.",
            status="active",
            created_at=now_utc - timedelta(minutes=30),
        )
        db.add_all([a_active_old, a_active_new, a_resolved_recent, a_resolved_old, a_other])
        db.commit()

        active_farmer = {"obj": farmer1}

        def override_get_db():
            yield db

        def override_get_current_farmer():
            return active_farmer["obj"]

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_farmer] = override_get_current_farmer

        client = TestClient(app, raise_server_exceptions=False)

        with patch("services.weather.fetch_field_weather", side_effect=_forbidden_weather):
            # 1. GET /alerts for farmer1
            tx_counts_before = count_rows(db)
            resp1 = client.get("/alerts")
            tx_counts_after = count_rows(db)
            assert tx_counts_before == tx_counts_after, "GET /alerts must not modify any table"
            assert resp1.status_code == 200, f"Expected 200, got {resp1.status_code}: {resp1.text}"
            body1 = resp1.json()
            print("\n=== SAMPLE GET /alerts RESPONSE ===")
            print(json.dumps(body1, indent=2))

            returned_ids = [item["id"] for item in body1["alerts"]]
            assert returned_ids == [a_active_new.id, a_active_old.id, a_resolved_recent.id], (
                f"Expected [active_new, active_old, resolved_recent], got {returned_ids}"
            )
            assert a_other.id not in returned_ids
            assert a_resolved_old.id not in returned_ids
            assert body1["active_count"] == 2
            assert body1["unread_count"] == 3
            assert all(item["field_name"] == "North Plot" for item in body1["alerts"])
            assert all(item["is_read"] is False for item in body1["alerts"])
            assert body1["alerts"][0]["params"] == {"moisture": 20, "dry_limit": 50}
            assert body1["alerts"][1]["params"] == {"age_value": 10, "age_unit": "hour"}
            assert body1["alerts"][2]["params"] is None
            print("  PASSED: GET /alerts filtering, ordering, counts, params, null-params row, and read-only check.")

            # 2. POST /alerts/{id}/read on farmer1's alert (and mark twice)
            resp_read = client.post(f"/alerts/{a_active_new.id}/read")
            assert resp_read.status_code == 200
            assert resp_read.json()["is_read"] is True
            assert resp_read.json()["params"] == {"moisture": 20, "dry_limit": 50}

            resp_read_twice = client.post(f"/alerts/{a_active_new.id}/read")
            assert resp_read_twice.status_code == 200
            assert resp_read_twice.json()["is_read"] is True

            resp_after_read = client.get("/alerts")
            assert resp_after_read.status_code == 200
            assert resp_after_read.json()["unread_count"] == 2
            print("  PASSED: POST /alerts/{id}/read works, idempotent on second call, unread_count drops.")

            # 3. POST /alerts/{id}/read on other farmer's alert and missing ID -> identical 404
            resp_other_404 = client.post(f"/alerts/{a_other.id}/read")
            resp_missing_404 = client.post("/alerts/999999/read")
            assert resp_other_404.status_code == 404
            assert resp_missing_404.status_code == 404
            assert resp_other_404.json() == resp_missing_404.json(), (
                f"404 messages must match: {resp_other_404.json()} vs {resp_missing_404.json()}"
            )
            print("  PASSED: other farmer's alert and missing alert return identical 404.")

            # 4. POST /alerts/read-all marks remaining unread alerts for farmer1 (2 visible + 1 old resolved = 3)
            resp_read_all = client.post("/alerts/read-all")
            assert resp_read_all.status_code == 200
            assert resp_read_all.json()["updated"] == 3, f"Expected 3 updated, got {resp_read_all.json()}"

            resp_after_all = client.get("/alerts")
            assert resp_after_all.status_code == 200
            assert resp_after_all.json()["unread_count"] == 0
            print("  PASSED: POST /alerts/read-all updated remaining unread alerts and unread_count is 0.")

            # 5. Empty farmer gets empty list and zero counts
            active_farmer["obj"] = empty_farmer
            resp_empty = client.get("/alerts")
            assert resp_empty.status_code == 200
            assert resp_empty.json() == {"alerts": [], "active_count": 0, "unread_count": 0}
            print("  PASSED: empty farmer receives empty list and zero counts.")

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
        print("\nAll 9 table counts match baseline (0 changes).")
    finally:
        db_final.close()

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
