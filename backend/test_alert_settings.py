"""Tests for per-field alert settings (PUT /fields/{id}/alert-settings and alert engine).

Uses TestClient with dependency overrides inside a rolled-back savepoint
transaction, and verifies all 9 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_alert_settings.py
"""

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models
from crop_targets import get_target_range
from database import SessionLocal, engine, get_db
from growth import get_growth_stage
from main import app
from routers.auth import get_current_farmer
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

    try:
        farmer1 = models.Farmer(
            farmer_id="test_alert_cfg_f1",
            name="Alert Settings Farmer 1",
            phone="9999999921",
            village="Village 1",
        )
        farmer2 = models.Farmer(
            farmer_id="test_alert_cfg_f2",
            name="Alert Settings Farmer 2",
            phone="9999999922",
            village="Village 2",
        )
        db.add_all([farmer1, farmer2])
        db.flush()

        field1 = models.Field(
            farmer_id=farmer1.farmer_id,
            nickname="Settings Plot",
            latitude=17.385,
            longitude=78.4867,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="test-alert-cfg-dev-1",
        )
        field2 = models.Field(
            farmer_id=farmer2.farmer_id,
            nickname="Other Farmer Plot",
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

        active_farmer = {"obj": farmer1}
        app.dependency_overrides[get_db] = lambda: (yield db)
        app.dependency_overrides[get_current_farmer] = lambda: active_farmer["obj"]
        client = TestClient(app)

        # 1. GET /fields and GET /fields/{id} include null alert settings by default
        r_list = client.get("/fields")
        assert r_list.status_code == 200
        f1_item = [f for f in r_list.json() if f["id"] == field1.id][0]
        assert f1_item["alert_dry_limit"] is None
        assert f1_item["alert_offline_hours"] is None
        assert f1_item["alert_rain_mm"] is None

        r_one = client.get(f"/fields/{field1.id}")
        assert r_one.status_code == 200
        assert r_one.json()["alert_dry_limit"] is None

        # 1b. GET /fields/{id}/alert-settings returns null saved values + defaults
        r_get_def = client.get(f"/fields/{field1.id}/alert-settings")
        assert r_get_def.status_code == 200
        assert r_get_def.json()["field_id"] == field1.id
        assert r_get_def.json()["dry_limit"] is None
        assert r_get_def.json()["offline_hours"] is None
        assert r_get_def.json()["rain_mm"] is None
        assert r_get_def.json()["defaults"]["offline_hours"] == 6
        assert r_get_def.json()["defaults"]["rain_mm"] == 20.0
        print("  PASSED: GET /fields, GET /fields/{id}, and GET /fields/{id}/alert-settings return defaults.")

        # 2. Validation errors (422)
        for bad in [
            {"dry_limit": 9},
            {"dry_limit": 86},
            {"offline_hours": 1},
            {"offline_hours": 73},
            {"rain_mm": 4},
            {"rain_mm": 101},
        ]:
            r_bad = client.put(f"/fields/{field1.id}/alert-settings", json=bad)
            assert r_bad.status_code == 422, f"Expected 422 for {bad}, got {r_bad.status_code}"
        print("  PASSED: 422 validation errors for out-of-range settings (including dry_limit <10 and >85).")

        # 2b. High-default crop (Rice Flowering -> dry default 75%) can set custom limit near its default
        rice_field = models.Field(
            farmer_id=farmer1.farmer_id,
            nickname="Rice Flowering Plot",
            latitude=17.388,
            longitude=78.488,
            area=2.0,
            area_unit="acres",
            crop="Rice",
            sowing_date=date.today() - timedelta(days=75),
            soil_type="Clay",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=False,
        )
        unknown_crop_field = models.Field(
            farmer_id=farmer1.farmer_id,
            nickname="Unknown Crop Plot",
            latitude=17.389,
            longitude=78.489,
            area=1.0,
            area_unit="acres",
            crop="Barley",
            sowing_date=None,
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=False,
        )
        db.add_all([rice_field, unknown_crop_field])
        db.flush()

        expected_rice_default = int(
            round(get_target_range("Rice", get_growth_stage(rice_field.sowing_date, "Rice"))[0])
        )
        assert expected_rice_default == 75

        r_rice_put = client.put(
            f"/fields/{rice_field.id}/alert-settings",
            json={"dry_limit": 80, "offline_hours": None, "rain_mm": None},
        )
        assert r_rice_put.status_code == 200
        assert r_rice_put.json()["dry_limit"] == 80
        assert r_rice_put.json()["defaults"]["dry_limit"] == expected_rice_default

        r_rice_max = client.put(
            f"/fields/{rice_field.id}/alert-settings",
            json={"dry_limit": 85},
        )
        assert r_rice_max.status_code == 200
        assert r_rice_max.json()["dry_limit"] == 85

        r_unknown_put = client.put(
            f"/fields/{unknown_crop_field.id}/alert-settings",
            json={"dry_limit": None},
        )
        assert r_unknown_put.status_code == 200
        assert r_unknown_put.json()["defaults"]["dry_limit"] == 45
        print("  PASSED: Rice Flowering (default 75%) accepts 80/85, and unknown crop/stage returns default 45.")

        # 3. Another farmer's field returns 404 (both GET and PUT)
        r_get_other = client.get(f"/fields/{field2.id}/alert-settings")
        assert r_get_other.status_code == 404
        r_other = client.put(
            f"/fields/{field2.id}/alert-settings",
            json={"dry_limit": 30, "offline_hours": 12, "rain_mm": 15},
        )
        assert r_other.status_code == 404
        print("  PASSED: 404 for another farmer's field (GET and PUT).")

        # 4. Save custom settings and verify response + GET /fields/{id}
        r_put = client.put(
            f"/fields/{field1.id}/alert-settings",
            json={"dry_limit": 40, "offline_hours": 12, "rain_mm": 15.0},
        )
        assert r_put.status_code == 200
        body_put = r_put.json()
        assert body_put["field_id"] == field1.id
        assert body_put["dry_limit"] == 40
        assert body_put["offline_hours"] == 12
        assert body_put["rain_mm"] == 15.0
        assert "defaults" in body_put
        assert body_put["defaults"]["offline_hours"] == 6
        assert body_put["defaults"]["rain_mm"] == 20.0

        r_one_after = client.get(f"/fields/{field1.id}")
        assert r_one_after.json()["alert_dry_limit"] == 40
        assert r_one_after.json()["alert_offline_hours"] == 12
        assert r_one_after.json()["alert_rain_mm"] == 15.0

        r_get_after = client.get(f"/fields/{field1.id}/alert-settings")
        assert r_get_after.status_code == 200
        assert r_get_after.json() == body_put
        print("  PASSED: PUT and GET /fields/{id}/alert-settings match saved limits and defaults.")

        # 5. Pure rule checks for custom dry_limit, offline_hours, rain_mm, and defaults
        base_facts = {
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "has_sensor": True,
            "soil_moisture_percent": 35.0,
            "reading_age_hours": 2.0,
            "dry_limit_percent": 50.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "pause_active": False,
            "scheduler_decision": {"blocked": False, "block_rule": None, "sessions": []},
        }

        # Default (None) -> 35% < 50% fires very_dry
        alerts_def = evaluate_alert_rules(base_facts)
        assert [a["alert_type"] for a in alerts_def] == ["very_dry"]
        assert alerts_def[0]["params"]["dry_limit"] == 50

        # Custom dry_limit = 30 -> 35% >= 30% does not fire
        alerts_low = evaluate_alert_rules({**base_facts, "alert_dry_limit": 30})
        assert alerts_low == []

        # Custom dry_limit = 40 -> 35% < 40% fires with params dry_limit=40
        alerts_high = evaluate_alert_rules({**base_facts, "alert_dry_limit": 40})
        assert [a["alert_type"] for a in alerts_high] == ["very_dry"]
        assert alerts_high[0]["params"]["dry_limit"] == 40

        # Custom offline_hours: 10h age fires at default (6h), does not fire at 12h
        stale_facts = {**base_facts, "soil_moisture_percent": 65.0, "reading_age_hours": 10.0}
        assert [a["alert_type"] for a in evaluate_alert_rules(stale_facts)] == ["sensor_offline"]
        assert evaluate_alert_rules({**stale_facts, "alert_offline_hours": 12}) == []

        # Custom rain_mm: 15mm does not fire at default (20mm), fires at 10mm
        rain_facts = {**base_facts, "soil_moisture_percent": 65.0, "rain_forecast_mm": 15.0}
        assert evaluate_alert_rules(rain_facts) == []
        rain_alerts = evaluate_alert_rules({**rain_facts, "alert_rain_mm": 10.0})
        assert [a["alert_type"] for a in rain_alerts] == ["heavy_rain"]
        print("  PASSED: custom dry_limit, offline_hours, rain_mm, and defaults in evaluate_alert_rules.")

        # 6. sync_alerts_for_field resolves active alert when limit lowers
        now_utc = datetime.now(timezone.utc)
        fake_facts_35 = {**base_facts, "field_name": field1.nickname}
        with patch("services.alerts.get_field_facts", return_value=dict(fake_facts_35)), patch(
            "services.weather.fetch_field_weather",
            side_effect=AssertionError("Must not call weather API"),
        ):
            # field1 currently has alert_dry_limit=40 -> 35% < 40% creates very_dry
            res_create = sync_alerts_for_field(db, field1, now=now_utc)
            assert res_create["created"] == ["very_dry"]

            # Lower dry_limit to 30 -> next sync resolves the active alert
            r_lower = client.put(
                f"/fields/{field1.id}/alert-settings",
                json={"dry_limit": 30, "offline_hours": 12, "rain_mm": 15.0},
            )
            assert r_lower.status_code == 200
            res_resolve = sync_alerts_for_field(db, field1, now=now_utc + timedelta(minutes=5))
            assert res_resolve["resolved"] == ["very_dry"]

            # Reset to null -> restores default behaviour (35% < 50% fires very_dry again)
            r_reset = client.put(
                f"/fields/{field1.id}/alert-settings",
                json={"dry_limit": None, "offline_hours": None, "rain_mm": None},
            )
            assert r_reset.status_code == 200
            assert r_reset.json()["dry_limit"] is None
            res_default_again = sync_alerts_for_field(db, field1, now=now_utc + timedelta(minutes=10))
            assert res_default_again["created"] == ["very_dry"]
        print("  PASSED: active alert resolves on limit change and null resets to default.")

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
