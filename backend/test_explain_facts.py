"""
Safe test suite for ml/explain_facts.py.

Safety requirements:
  1. At the start, it REFUSES to run if the session is not inside an active
     transaction that will be rolled back.
  2. Runs Part A (existing production fields 1, 3, 9; read-only verification).
  3. Runs Part B (synthetic cases B1–B5 inside the rolled-back transaction):
     - b1: fresh reading, very dry soil → model_answer filled, sessions shown
     - b2: fresh reading, wet soil → model_answer filled, sessions empty
     - b3: fresh reading + irrigation log 2 h ago → pause_active=True, block_rule='pause'
     - b4: fresh reading, dry soil, 25 mm rain forecast → block_rule='rain_heavy'
     - b5: rain-fed field → irrigation_type='rain-fed', block_rule='rain-fed'
     - Inside-transaction counts verified before and after get_field_facts (Δ = 0).
     - fetch_field_weather patched to guarantee 0 calls.
  4. Rolls back the transaction.
  5. At the end, checks that all 8 table counts equal the counts at the start.
     If ANY differ, prints FAILED in capital letters and exits with code 1.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_explain_facts.py
"""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

# ---------------------------------------------------------------------------
# Path bootstrap
# ---------------------------------------------------------------------------
_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from sqlalchemy.orm import Session
from database import engine, SessionLocal
import models
from ml.explain_facts import get_field_facts

ALL_TABLES = [
    ("farmers",            models.Farmer),
    ("auth_tokens",        models.AuthToken),
    ("fields",             models.Field),
    ("sensor_readings",    models.SensorReading),
    ("weather_readings",   models.WeatherReading),
    ("forecast_snapshots", models.ForecastSnapshot),
    ("recommendations",    models.Recommendation),
    ("irrigation_logs",    models.IrrigationLog),
]


def _jsonable(obj):
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, datetime):
        return obj.isoformat()
    return obj


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict):
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


def show_delta(before: dict, after: dict, label: str = "DELTA (after − before)") -> bool:
    print(f"\n>>> {label} <<<")
    all_ok = True
    for name, _ in ALL_TABLES:
        d = after[name] - before[name]
        flag = "  ← ✗ UNEXPECTED CHANGE" if d != 0 else ""
        print(f"  {name:<22}: {d:+d}{flag}")
        if d != 0:
            all_ok = False
    if all_ok:
        print("  ✓ Every difference is 0.")
    else:
        print("  FAILED: some rows changed.")
    return all_ok


def run_facts_obj(db: Session, field: models.Field, label: str) -> dict:
    print("\n" + "=" * 72)
    print(f"  {label}  (field id={field.id})")
    print("=" * 72)
    facts = get_field_facts(db, field)
    print(json.dumps(_jsonable(facts), indent=2, ensure_ascii=False))
    return facts


def run_facts_id(db: Session, field_id: int, label: str) -> dict:
    print("\n" + "=" * 72)
    print(f"  {label}  (field id={field_id})")
    print("=" * 72)
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if field is None:
        print(f"  [SKIP] Field {field_id} not found.")
        return {}
    facts = get_field_facts(db, field)
    print(json.dumps(_jsonable(facts), indent=2, ensure_ascii=False))
    return facts


# ---------------------------------------------------------------------------
# Synthetic object builders (must run within transaction)
# ---------------------------------------------------------------------------

def _get_or_create_farmer(db: Session) -> str:
    farmer = db.query(models.Farmer).filter(models.Farmer.farmer_id == "farmer_001").first()
    if farmer is not None:
        return farmer.farmer_id
    any_farmer = db.query(models.Farmer).first()
    if any_farmer is not None:
        return any_farmer.farmer_id
    raise RuntimeError("No farmer found in DB; cannot run synthetic tests.")


def _make_field(db: Session, farmer_id: str, **kwargs) -> models.Field:
    defaults = dict(
        farmer_id=farmer_id,
        nickname="Rollback Test Field",
        latitude=12.9716,
        longitude=77.5946,
        area=1.0,
        area_unit="acres",
        crop="Wheat",
        sowing_date=(datetime.now(timezone.utc).date() - timedelta(days=40)),
        soil_type="Loamy",
        water_source="Borewell",
        irrigation_method="Drip",
        has_sensor=True,
        device_id="dev-test-1",
    )
    defaults.update(kwargs)
    field = models.Field(**defaults)
    db.add(field)
    db.flush()
    return field


def _add_reading(db: Session, field: models.Field,
                 moisture_pct: float, age_minutes: float = 3.0) -> models.SensorReading:
    t = datetime.now(timezone.utc) - timedelta(minutes=age_minutes)
    reading = models.SensorReading(
        time=t,
        device_id=field.device_id or f"rollback-dev-{field.id}",
        field_id=field.id,
        raw_value=int(moisture_pct),
        moisture_percent=moisture_pct,
        source="sensor",
    )
    db.add(reading)
    db.flush()
    return reading


def _add_forecast_snapshot(db: Session, field: models.Field,
                            daily_rain_mm: float = 0.0) -> models.ForecastSnapshot:
    today = datetime.now(timezone.utc).date().isoformat()
    tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    daily_summary = [
        {
            "date": today,
            "temp_min_c": 20.0, "temp_max_c": 30.0,
            "avg_humidity_percent": 60.0,
            "total_rain_mm": daily_rain_mm,
            "max_rain_chance_percent": 80.0 if daily_rain_mm > 0 else 0.0,
            "rain_expected": daily_rain_mm > 0,
        },
        {
            "date": tomorrow,
            "temp_min_c": 20.0, "temp_max_c": 30.0,
            "avg_humidity_percent": 60.0,
            "total_rain_mm": daily_rain_mm,
            "max_rain_chance_percent": 80.0 if daily_rain_mm > 0 else 0.0,
            "rain_expected": daily_rain_mm > 0,
        },
    ]
    snap = models.ForecastSnapshot(
        field_id=field.id,
        fetched_at=datetime.now(timezone.utc),
        rain_next_24h_mm=daily_rain_mm,
        rain_chance_next_24h=80.0 if daily_rain_mm > 0 else 0.0,
        max_temp_next_24h=30.0,
        daily_summary=daily_summary,
    )
    db.add(snap)
    db.flush()
    return snap


def _add_irrigation_log(db: Session, field: models.Field,
                         hours_ago: float = 2.0) -> models.IrrigationLog:
    t = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    log = models.IrrigationLog(
        field_id=field.id,
        started_at=t,
        irrigated_at=t,
        duration_minutes=30,
        source="farmer",
        event_source="farmer_tap",
        created_at=t,
    )
    db.add(log)
    db.flush()
    return log


# ---------------------------------------------------------------------------
# Test Runner
# ---------------------------------------------------------------------------

def run_tests():
    # -----------------------------------------------------------------------
    # Step 0: Record baseline table counts before the test begins
    # -----------------------------------------------------------------------
    db_init = SessionLocal()
    counts_start = count_rows(db_init)
    db_init.close()
    print_counts("ROW COUNTS AT START (baseline)", counts_start)

    # -----------------------------------------------------------------------
    # Step 1: Open raw connection and transaction
    # -----------------------------------------------------------------------
    conn = engine.connect()
    trans = conn.begin()
    db = Session(bind=conn)

    # SAFETY CHECK: Refuse to run if session is not in a rollback transaction
    if not conn.in_transaction():
        conn.close()
        print("FAILED: REFUSING TO RUN: database connection is not inside an active transaction that will be rolled back.")
        sys.exit(1)
    if not trans.is_active:
        conn.close()
        print("FAILED: REFUSING TO RUN: transaction is not active.")
        sys.exit(1)

    print("\n✓ Safety check passed: session is inside an active transaction that will be rolled back.")

    weather_api_calls = 0

    def mock_fetch_weather(*args, **kwargs):
        nonlocal weather_api_calls
        weather_api_calls += 1
        raise AssertionError("fetch_field_weather was called! get_field_facts must remain strictly read-only.")

    try:
        # -------------------------------------------------------------------
        # PART A: Existing production fields
        # -------------------------------------------------------------------
        print("\n" + "#" * 72)
        print("# PART A: Existing production fields")
        print("#" * 72)
        run_facts_id(db, 1, "Field 1 — Wheat sensor (stale reading > 6 h)")
        run_facts_id(db, 3, "Field 3 — Rice Canal manual (stale reading > 6 h)")
        run_facts_id(db, 9, "Field 9 — Mustard Borewell (no reading)")

        # -------------------------------------------------------------------
        # PART B: Synthetic test cases B1–B5
        # -------------------------------------------------------------------
        print("\n" + "#" * 72)
        print("# PART B: Synthetic test cases B1–B5 inside transaction")
        print("#" * 72)

        farmer_id = _get_or_create_farmer(db)

        # B1: fresh reading, very dry soil
        field_b1 = _make_field(db, farmer_id, crop="Wheat",
                                nickname="B1 Very Dry Wheat", device_id="dev-b1",
                                sowing_date=datetime.now(timezone.utc).date() - timedelta(days=40))
        _add_reading(db, field_b1, moisture_pct=10.0, age_minutes=3)
        _add_forecast_snapshot(db, field_b1, daily_rain_mm=0.0)

        # B2: fresh reading, wet soil
        field_b2 = _make_field(db, farmer_id, crop="Wheat",
                                nickname="B2 Wet Wheat", device_id="dev-b2",
                                sowing_date=datetime.now(timezone.utc).date() - timedelta(days=40))
        _add_reading(db, field_b2, moisture_pct=75.0, age_minutes=3)
        _add_forecast_snapshot(db, field_b2, daily_rain_mm=0.0)

        # B3: fresh reading + irrigation log 2 hours ago
        field_b3 = _make_field(db, farmer_id, crop="Wheat",
                                nickname="B3 Paused Wheat", device_id="dev-b3",
                                sowing_date=datetime.now(timezone.utc).date() - timedelta(days=40))
        _add_reading(db, field_b3, moisture_pct=20.0, age_minutes=3)
        _add_forecast_snapshot(db, field_b3, daily_rain_mm=0.0)
        _add_irrigation_log(db, field_b3, hours_ago=2.0)

        # B4: fresh reading, dry soil, 25 mm rain forecast
        field_b4 = _make_field(db, farmer_id, crop="Wheat",
                                nickname="B4 Heavy Rain Wheat", device_id="dev-b4",
                                sowing_date=datetime.now(timezone.utc).date() - timedelta(days=40))
        _add_reading(db, field_b4, moisture_pct=20.0, age_minutes=3)
        _add_forecast_snapshot(db, field_b4, daily_rain_mm=12.5)

        # B5: rain-fed field
        field_b5 = _make_field(db, farmer_id, crop="Rice", water_source="Rain-fed",
                                nickname="B5 Rain-Fed Rice", has_sensor=False, device_id=None,
                                sowing_date=datetime.now(timezone.utc).date() - timedelta(days=30))
        _add_reading(db, field_b5, moisture_pct=50.0, age_minutes=3)
        _add_forecast_snapshot(db, field_b5, daily_rain_mm=0.0)

        # Count tables inside transaction AFTER test data added
        counts_after_setup = count_rows(db)
        print_counts("ROW COUNTS INSIDE TRANSACTION (after test data added)", counts_after_setup)

        # Run get_field_facts on B1..B5 with weather API call guarded
        with patch("services.weather.fetch_field_weather", side_effect=mock_fetch_weather):
            f1 = run_facts_obj(db, field_b1, "CASE B1 — fresh reading, very dry soil (10 %)")
            assert f1.get("model_answer") is not None, "B1: model_answer must not be None"
            assert f1["model_answer"]["irrigate"] is True, "B1: irrigate must be True for very dry soil"
            assert not f1["scheduler_decision"]["blocked"], "B1: scheduler must not be blocked"
            assert f1["scheduler_decision"]["sessions"], "B1: scheduler must show sessions"
            print("  ✓ B1 assertions passed (model_answer filled, sessions shown)")

            f2 = run_facts_obj(db, field_b2, "CASE B2 — fresh reading, wet soil (75 %)")
            assert f2.get("model_answer") is not None, "B2: model_answer must not be None"
            assert f2["moisture_gap"] > 0, "B2: moisture_gap must be positive for wet soil"
            assert f2["scheduler_decision"]["sessions"] == [], "B2: scheduler sessions should be empty"
            print("  ✓ B2 assertions passed (model_answer filled, 0 sessions)")

            f3 = run_facts_obj(db, field_b3, "CASE B3 — fresh reading + irrigation log 2 h ago")
            assert f3["pause_active"] is True, "B3: pause_active must be True"
            assert f3["scheduler_decision"]["blocked"] is True, "B3: blocked must be True"
            assert f3["scheduler_decision"]["block_rule"] == "pause", "B3: block_rule must be 'pause'"
            print("  ✓ B3 assertions passed (pause_active=True, block_rule='pause')")

            f4 = run_facts_obj(db, field_b4, "CASE B4 — fresh reading, dry soil, 25 mm rain forecast")
            assert f4["rain_forecast_mm"] >= 20.0, f"B4: rain_forecast_mm={f4['rain_forecast_mm']} must be >= 20"
            assert f4["scheduler_decision"]["blocked"] is True, "B4: blocked must be True"
            assert f4["scheduler_decision"]["block_rule"] == "rain_heavy", "B4: block_rule must be 'rain_heavy'"
            print("  ✓ B4 assertions passed (rain_forecast >= 20 mm, block_rule='rain_heavy')")

            f5 = run_facts_obj(db, field_b5, "CASE B5 — rain-fed field (water_source='Rain-fed')")
            assert f5["irrigation_type"] == "rain-fed", "B5: irrigation_type must be 'rain-fed'"
            assert f5["scheduler_decision"]["blocked"] is True, "B5: blocked must be True"
            assert f5["scheduler_decision"]["block_rule"] == "rain-fed", "B5: block_rule must be 'rain-fed'"
            print("  ✓ B5 assertions passed (irrigation_type='rain-fed', block_rule='rain-fed')")

        # Count tables inside transaction RIGHT AFTER get_field_facts
        counts_after_facts = count_rows(db)
        print_counts("ROW COUNTS INSIDE TRANSACTION (right after get_field_facts)", counts_after_facts)

        delta_inside_ok = show_delta(counts_after_setup, counts_after_facts,
                                     "DELTA INSIDE TRANSACTION (after get_field_facts − after test data added)")
        if not delta_inside_ok:
            print("FAILED: get_field_facts wrote or deleted rows inside the transaction!")
            sys.exit(1)

        print(f"\n>>> WEATHER API CALLS DURING get_field_facts <<<")
        print(f"  Calls to fetch_field_weather: {weather_api_calls}")
        if weather_api_calls != 0:
            print(f"FAILED: weather API was called {weather_api_calls} times during get_field_facts!")
            sys.exit(1)
        print("  ✓ Confirmed 0 calls to weather API / fetch_field_weather.")

    finally:
        # Roll back transaction
        db.close()
        trans.rollback()
        conn.close()

    # -----------------------------------------------------------------------
    # Step 2: Verification on fresh session against counts_start
    # -----------------------------------------------------------------------
    db_final = SessionLocal()
    try:
        counts_end = count_rows(db_final)
        print_counts("ROW COUNTS AT END (fresh session after rollback)", counts_end)

        all_equal = show_delta(counts_start, counts_end,
                               "FINAL VERIFICATION (counts at end − counts at start)")
        if not all_equal:
            print("\nFAILED")
            sys.exit(1)
        else:
            print("\nPASSED: all 8 table counts equal the counts at the start.")
    finally:
        db_final.close()


if __name__ == "__main__":
    run_tests()
