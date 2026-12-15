"""
Test suite for GET /fields/{field_id}/explain endpoint using FastAPI TestClient.

Validates:
1. No auth token returns 401 Unauthorized.
2. Another farmer's field returns 404 Not Found.
3. Missing field ID returns 404 Not Found.
4. Real fields of farmer_001 with no recommendation return 200 with valid schema.
5. Field with pending recommendation returns 200 with sessions agreeing with saved recommendation.
6. Field with done recommendation/session returns 200 with headline confirming sessions are done.
7. Table row counts for all 8 tables counted before and after all calls — every difference must be 0.
8. Zero calls to OpenWeatherMap API (fetch_field_weather patched to raise if called).

NO rows are persisted.
"""

import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models
import services.weather
from database import SessionLocal, engine, get_db
from main import app
from ml.scheduler import slots_from_recommendation
from routers.auth import get_current_farmer

TABLES = [
    models.Farmer,
    models.AuthToken,
    models.Field,
    models.SensorReading,
    models.WeatherReading,
    models.ForecastSnapshot,
    models.Recommendation,
    models.IrrigationLog,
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
]


def count_tables(session: Session) -> Dict[str, int]:
    return {model.__tablename__: session.query(model).count() for model in TABLES}


def validate_explanation_response(body: Dict[str, Any], field_id: int):
    """Validate JSON response against schema and plain-language rules."""
    assert body.get("field_id") == field_id, f"Expected field_id {field_id}, got {body.get('field_id')}"
    action = body.get("action")
    headline = body.get("headline", "")
    reasons = body.get("reasons", [])

    assert action in ("water", "wait", "check"), f"Invalid action: {action}"
    assert isinstance(headline, str) and len(headline) > 0, "Headline must be a non-empty string"
    assert isinstance(reasons, list), "Reasons must be a list"
    assert len(reasons) <= 4, f"Reasons count exceeds 4: got {len(reasons)}"

    all_texts = [headline] + reasons
    for text in all_texts:
        sentences = [s.strip() for s in text.split(".") if s.strip()]
        for s in sentences:
            words = s.split()
            assert len(words) <= 15, f"Sentence exceeds 15 words ({len(words)}): '{s}'"
        lower = text.lower()
        for banned in BANNED_WORDS:
            assert banned not in lower, f"Banned word '{banned}' found in text: '{text}'"


def main():
    print("=" * 72)
    print("TESTING GET /fields/{field_id}/explain")
    print("=" * 72)

    # 1. Baseline table counts
    db = SessionLocal()
    counts_before = count_tables(db)
    print("\n>>> TABLE ROW COUNTS BEFORE ALL CALLS (baseline) <<<")
    for tbl, cnt in counts_before.items():
        print(f"  {tbl:<22}: {cnt}")

    farmer_001 = db.query(models.Farmer).filter(models.Farmer.farmer_id == "farmer_001").first()
    assert farmer_001 is not None, "farmer_001 not found in database!"
    db.close()

    # 2. Patch fetch_field_weather to ensure zero external calls
    weather_calls = 0

    def mock_fetch_field_weather(*args, **kwargs):
        nonlocal weather_calls
        weather_calls += 1
        raise RuntimeError("CRITICAL: fetch_field_weather called during explain endpoint test!")

    patcher = patch.object(services.weather, "fetch_field_weather", side_effect=mock_fetch_field_weather)
    patcher.start()

    client = TestClient(app)

    try:
        # -------------------------------------------------------------------
        # Test 1: No auth token gives 401
        # -------------------------------------------------------------------
        print("\n--- Test 1: Request with no auth token ---")
        app.dependency_overrides.pop(get_current_farmer, None)
        resp = client.get("/fields/1/explain")
        print(f"Status: {resp.status_code}, Body: {resp.json()}")
        assert resp.status_code == 401, f"Expected 401, got {resp.status_code}"
        print("✓ 401 Unauthorized verified when no token is passed.")

        # Set up dependency override for farmer_001 (no auth_tokens created)
        app.dependency_overrides[get_current_farmer] = lambda: farmer_001

        # -------------------------------------------------------------------
        # Test 2: Another farmer's field gives 404
        # -------------------------------------------------------------------
        print("\n--- Test 2: Another farmer's field (Field 83 belongs to farmer_003) ---")
        resp = client.get("/fields/83/explain")
        print(f"Status: {resp.status_code}, Body: {resp.json()}")
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}"
        print("✓ 404 Not Found verified for field belonging to another farmer.")

        # -------------------------------------------------------------------
        # Test 3: Missing field ID gives 404
        # -------------------------------------------------------------------
        print("\n--- Test 3: Missing field ID (Field 999999) ---")
        resp = client.get("/fields/999999/explain")
        print(f"Status: {resp.status_code}, Body: {resp.json()}")
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}"
        print("✓ 404 Not Found verified for non-existent field ID.")

        # -------------------------------------------------------------------
        # Test 4: Real fields of farmer_001 with no active recommendation
        # -------------------------------------------------------------------
        print("\n--- Test 4: Real fields of farmer_001 (no active saved recommendation) ---")
        for fid in [1, 3, 9]:
            resp = client.get(f"/fields/{fid}/explain")
            print(f"\nField {fid}:")
            print(f"Status: {resp.status_code}")
            body = resp.json()
            print(json.dumps(body, indent=2))
            assert resp.status_code == 200, f"Expected 200 for field {fid}, got {resp.status_code}: {body}"
            validate_explanation_response(body, fid)
            print(f"✓ Field {fid} returned 200 with valid schema, <=15 words/sentence, 0 banned words.")

        # -------------------------------------------------------------------
        # Test 5: Field with a pending recommendation (compare explain sessions)
        # -------------------------------------------------------------------
        print("\n--- Test 5: Field with a pending recommendation (inside rollback tx) ---")
        conn = engine.connect()
        trans = conn.begin()
        tx_db = Session(bind=conn)
        app.dependency_overrides[get_db] = lambda: tx_db

        try:
            now_utc = datetime.now(timezone.utc)
            # Ensure Field 1 has a fresh reading so the saved pending recommendation is active
            tx_db.add(models.SensorReading(
                time=now_utc - timedelta(minutes=10),
                device_id="sensor-test-fresh-1",
                field_id=1,
                raw_value=1500,
                moisture_percent=20.0,
                source="sensor",
            ))
            tx_db.flush()

            # Add a pending recommendation: 75 minutes scheduled starting now
            rec_pending = models.Recommendation(
                field_id=1,
                created_at=now_utc,
                action="water",
                duration_minutes=75,
                water_at=now_utc,
                advice_text="Water 75 minutes",
                status="pending",
                source="ml",
            )
            tx_db.add(rec_pending)
            tx_db.flush()
            tx_db.refresh(rec_pending)

            # Get expected sessions from recommendation
            expected_slots = slots_from_recommendation(rec_pending, db=tx_db)
            print(f"Saved recommendation slots: {expected_slots}")

            resp = client.get("/fields/1/explain")
            assert resp.status_code == 200
            body = resp.json()
            print(f"Explain response:\n{json.dumps(body, indent=2)}")

            validate_explanation_response(body, 1)
            assert body["action"] == "water", f"Expected action 'water', got {body['action']}"

            # Check that every session duration from saved recommendation appears in explain
            full_text = body["headline"] + " " + " ".join(body["reasons"])
            for s in expected_slots:
                dur_str = str(s["duration_minutes"])
                assert dur_str in full_text, f"Session duration {dur_str} min not found in explain output!"

            # Verify no old reading sentence is included when explain comes from saved recommendation
            assert "reading" not in full_text.lower(), "Old reading sentence must not appear when from saved rec"
            assert "outdated" not in full_text.lower(), "Outdated reading sentence must not appear when from saved rec"
            assert "last soil" not in full_text.lower(), "Last soil reading sentence must not appear when from saved rec"

            print("✓ Pending recommendation verified: explain sessions agree with saved recommendation, no old reading sentence.")
        finally:
            trans.rollback()
            conn.close()
            app.dependency_overrides.pop(get_db, None)

        # -------------------------------------------------------------------
        # Test 5b: Field with a pending recommendation AND stale reading -> check
        # -------------------------------------------------------------------
        print("\n--- Test 5b: Field with pending recommendation and stale reading (inside rollback tx) ---")
        conn = engine.connect()
        trans = conn.begin()
        tx_db = Session(bind=conn)
        app.dependency_overrides[get_db] = lambda: tx_db

        try:
            now_utc = datetime.now(timezone.utc)
            rec_pending_stale = models.Recommendation(
                field_id=1,
                created_at=now_utc,
                action="water",
                duration_minutes=75,
                water_at=now_utc,
                advice_text="Water 75 minutes",
                status="pending",
                source="ml",
            )
            tx_db.add(rec_pending_stale)
            tx_db.flush()

            resp = client.get("/fields/1/explain")
            assert resp.status_code == 200
            body = resp.json()
            print(f"Explain response (stale reading + pending rec):\n{json.dumps(body, indent=2)}")

            validate_explanation_response(body, 1)
            assert body["action"] == "check", f"Expected action 'check', got {body['action']}"
            print("✓ Stale reading overrides pending recommendation: action is 'check'.")
        finally:
            trans.rollback()
            conn.close()
            app.dependency_overrides.pop(get_db, None)

        # -------------------------------------------------------------------
        # Test 6: Field with a done recommendation (all sessions completed)
        # -------------------------------------------------------------------
        print("\n--- Test 6: Field with all sessions done (inside rollback tx) ---")
        conn = engine.connect()
        trans = conn.begin()
        tx_db = Session(bind=conn)
        app.dependency_overrides[get_db] = lambda: tx_db

        try:
            now_utc = datetime.now(timezone.utc)
            tx_db.add(models.SensorReading(
                time=now_utc - timedelta(minutes=10),
                device_id="sensor-test-fresh-done-1",
                field_id=1,
                raw_value=1500,
                moisture_percent=20.0,
                source="sensor",
            ))
            rec_done = models.Recommendation(
                field_id=1,
                created_at=now_utc - timedelta(hours=8),
                action="water",
                duration_minutes=60,
                water_at=now_utc - timedelta(hours=8),
                advice_text="Water 60 minutes",
                status="done",
                source="ml",
            )
            tx_db.add(rec_done)
            tx_db.flush()
            tx_db.refresh(rec_done)

            log_done = models.IrrigationLog(
                field_id=1,
                started_at=now_utc - timedelta(hours=7),
                irrigated_at=now_utc - timedelta(hours=7),
                created_at=now_utc - timedelta(hours=7),
                duration_minutes=60,
                water_liters=1000,
                source="farmer",
                event_source="farmer_tap",
                recommendation_id=rec_done.id,
            )
            tx_db.add(log_done)
            tx_db.flush()

            expected_slots = slots_from_recommendation(rec_done, db=tx_db)
            print(f"Saved recommendation slots (all done): {expected_slots}")
            assert all(s["done"] for s in expected_slots), "Slots should be marked done!"

            resp = client.get("/fields/1/explain")
            assert resp.status_code == 200
            body = resp.json()
            print(f"Explain response:\n{json.dumps(body, indent=2)}")

            validate_explanation_response(body, 1)
            assert body["action"] == "wait", f"Expected action 'wait', got {body['action']}"
            assert body["headline"] == "You have watered as planned today.", (
                f"Expected all_sessions_done headline, got '{body['headline']}'"
            )
            print("✓ Done recommendation verified: headline confirms 'You have watered as planned today.' and action is 'wait'.")
        finally:
            trans.rollback()
            conn.close()
            app.dependency_overrides.pop(get_db, None)

        # -------------------------------------------------------------------
        # Test 7: Also check if any persistent pending or done recs exist in DB
        # -------------------------------------------------------------------
        check_db = SessionLocal()
        cutoff_24h = datetime.now(timezone.utc) - timedelta(hours=24)
        pers_pending = (
            check_db.query(models.Recommendation)
            .join(models.Field)
            .filter(
                models.Field.farmer_id == "farmer_001",
                models.Recommendation.status == "pending",
            )
            .first()
        )
        if pers_pending:
            print(f"\nFound existing persistent pending recommendation on field {pers_pending.field_id}:")
            resp = client.get(f"/fields/{pers_pending.field_id}/explain")
            assert resp.status_code == 200
            validate_explanation_response(resp.json(), pers_pending.field_id)
            print("✓ Persistent pending recommendation verified.")
        else:
            print("\nNote: 0 persistent pending recommendations in database (verified via rollback transaction).")

        pers_done = (
            check_db.query(models.Recommendation)
            .join(models.Field)
            .filter(
                models.Field.farmer_id == "farmer_001",
                models.Recommendation.status == "done",
                models.Recommendation.created_at >= cutoff_24h,
            )
            .first()
        )
        if pers_done:
            print(f"\nFound existing persistent done recommendation on field {pers_done.field_id}:")
            resp = client.get(f"/fields/{pers_done.field_id}/explain")
            assert resp.status_code == 200
            validate_explanation_response(resp.json(), pers_done.field_id)
            print("✓ Persistent done recommendation verified.")
        else:
            print("Note: 0 persistent done recommendations within 24h in database (verified via rollback transaction).")
        check_db.close()

    finally:
        patcher.stop()
        app.dependency_overrides.clear()

    # 3. Verify counts after all calls
    db = SessionLocal()
    counts_after = count_tables(db)
    db.close()

    print("\n" + "=" * 72)
    print(">>> ROW COUNTS COMPARISON (Before vs After) <<<")
    print("=" * 72)
    all_diffs_zero = True
    for tbl in counts_before:
        cb = counts_before[tbl]
        ca = counts_after[tbl]
        diff = ca - cb
        diff_str = f"+{diff}" if diff > 0 else str(diff)
        print(f"  {tbl:<22}: before={cb:<5} after={ca:<5} diff={diff_str}")
        if diff != 0:
            all_diffs_zero = False

    print(f"\n>>> WEATHER API CALLS DURING EXPLAIN ENDPOINT CALLS <<<")
    print(f"  Calls to fetch_field_weather: {weather_calls}")
    if weather_calls != 0:
        all_diffs_zero = False

    print("\n" + "=" * 72)
    if all_diffs_zero and weather_calls == 0:
        print("PASSED: All table counts equal baseline (delta = 0). Zero weather API calls.")
        print("=" * 72)
    else:
        print("FAILED: Table count delta != 0 or weather API was called.")
        print("=" * 72)
        sys.exit(1)


if __name__ == "__main__":
    main()
