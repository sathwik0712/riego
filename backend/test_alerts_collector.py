"""Tests for alert synchronization inside the collector (services/collector.py).

Verifies (inside a rolled-back transaction):
1. run_collection_once calls sync_alerts_for_field for each field with coordinates.
2. For each field, sync_alerts_for_field runs strictly AFTER that field's weather refresh.
3. One field's sync_alerts_for_field raising an error does not stop the next field.
4. Weather fetch is patched with fixed fake data; real weather API is never called.
5. All 9 table counts match baseline at start and end on a fresh SessionLocal().

Usage:
    /Users/sathivik/myenv/bin/python backend/test_alerts_collector.py
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models
from database import SessionLocal, engine
from services import collector
from services.alerts import sync_alerts_for_field as real_sync_alerts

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


class _NoCloseSessionProxy:
    """Forwards everything to the savepoint Session except close()."""

    def __init__(self, session: Session):
        self._session = session

    def close(self) -> None:
        pass

    def __getattr__(self, item):
        return getattr(self._session, item)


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
            farmer_id="test_col_alerts_farmer",
            name="Collector Alerts Farmer",
            phone="9999999996",
            village="Test Village",
        )
        db.add(farmer)
        db.flush()

        sowing = (datetime.now(timezone.utc) - timedelta(days=35)).date()
        f1 = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Collector Field 1",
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
            device_id="test-col-dev-1",
        )
        f2 = models.Field(
            farmer_id=farmer.farmer_id,
            nickname="Collector Field 2",
            latitude=17.390,
            longitude=78.490,
            area=1.5,
            area_unit="acres",
            crop="Wheat",
            sowing_date=sowing,
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="test-col-dev-2",
        )
        db.add_all([f1, f2])
        db.commit()
        f1_id, f2_id = f1.id, f2.id

        # ------------------------------------------------------------------
        # Test 1: Order check (weather -> sync_alerts per field) + all fields
        # ------------------------------------------------------------------
        call_log = []
        now_iso = datetime.now(timezone.utc).isoformat()
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        def fake_weather(sess: Session, field: models.Field):
            call_log.append(("weather", field.id))
            snap = models.ForecastSnapshot(
                field_id=field.id,
                daily_summary=[{"date": today_str, "total_rain_mm": 0.0, "rain_expected": False}],
            )
            sess.add(snap)
            sess.commit()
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
                    {"date": today_str, "total_rain_mm": 0.0, "rain_expected": False}
                ],
            }

        def tracked_sync(sess: Session, field: models.Field):
            call_log.append(("sync", field.id))
            return real_sync_alerts(sess, field)

        with (
            patch("services.collector.SessionLocal", return_value=_NoCloseSessionProxy(db)),
            patch("services.collector.PAUSE_BETWEEN_FIELDS_SECONDS", 0),
            patch("services.collector.AUTO_RECOMMEND_ENABLED", False),
            patch("services.collector.fetch_field_weather", side_effect=fake_weather),
            patch("services.weather.fetch_field_weather", side_effect=fake_weather),
            patch("services.collector.sync_alerts_for_field", side_effect=tracked_sync),
        ):
            summary1 = collector.run_collection_once()

        # Check both test fields were synced and each sync immediately followed its weather call
        assert ("weather", f1_id) in call_log and ("sync", f1_id) in call_log
        assert ("weather", f2_id) in call_log and ("sync", f2_id) in call_log
        idx_w1 = call_log.index(("weather", f1_id))
        idx_s1 = call_log.index(("sync", f1_id))
        idx_w2 = call_log.index(("weather", f2_id))
        idx_s2 = call_log.index(("sync", f2_id))
        assert idx_s1 == idx_w1 + 1, f"Expected sync immediately after weather for f1, got {call_log}"
        assert idx_s2 == idx_w2 + 1, f"Expected sync immediately after weather for f2, got {call_log}"
        assert summary1["alert_error"] == 0
        print("  PASSED: collector synced alerts for each field strictly after its weather refresh.")

        # ------------------------------------------------------------------
        # Test 2: Error on one field's sync does not stop the next field
        # ------------------------------------------------------------------
        synced_after_err = []

        def flaky_sync(sess: Session, field: models.Field):
            if field.id == f1_id:
                raise RuntimeError("Simulated alert sync failure on field 1")
            synced_after_err.append(field.id)
            return real_sync_alerts(sess, field)

        with (
            patch("services.collector.SessionLocal", return_value=_NoCloseSessionProxy(db)),
            patch("services.collector.PAUSE_BETWEEN_FIELDS_SECONDS", 0),
            patch("services.collector.AUTO_RECOMMEND_ENABLED", False),
            patch("services.collector.fetch_field_weather", side_effect=fake_weather),
            patch("services.weather.fetch_field_weather", side_effect=fake_weather),
            patch("services.collector.sync_alerts_for_field", side_effect=flaky_sync),
        ):
            summary2 = collector.run_collection_once()

        assert f2_id in synced_after_err, "Field 2 must still be synced after Field 1 sync raises"
        assert summary2["alert_error"] >= 1
        print("  PASSED: error in one field's alert sync did not stop subsequent fields.")

        # ------------------------------------------------------------------
        # Test 3: 5-minute alert sync loop (run_alert_sync_once)
        # ------------------------------------------------------------------
        def _forbidden_weather(*args, **kwargs):
            raise AssertionError("fetch_field_weather must never be called by 5-minute alert sync")

        five_min_synced = []

        def tracked_five_min_sync(sess: Session, field: models.Field):
            if field.id == f1_id:
                raise RuntimeError("Simulated 5-minute sync failure on field 1")
            five_min_synced.append(field.id)
            return real_sync_alerts(sess, field)

        with (
            patch("services.collector.SessionLocal", return_value=_NoCloseSessionProxy(db)),
            patch("services.collector.fetch_field_weather", side_effect=_forbidden_weather),
            patch("services.weather.fetch_field_weather", side_effect=_forbidden_weather),
            patch("services.collector.sync_alerts_for_field", side_effect=tracked_five_min_sync),
        ):
            summary3 = collector.run_alert_sync_once()

        assert f2_id in five_min_synced, "Field 2 must still be synced in 5-min loop after Field 1 fails"
        assert summary3["error"] >= 1
        assert summary3["total"] >= 2
        print("  PASSED: 5-minute alert sync calls sync per field without weather API and isolates errors.")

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


if __name__ == "__main__":
    sys.exit(main())
