"""Tests for Sarvam translation client and explain/ask translation endpoints.

Uses TestClient with dependency overrides inside a rolled-back savepoint
transaction, patches Sarvam HTTP calls (never makes real Sarvam requests),
and verifies all 9 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_translate.py
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models
from database import SessionLocal, engine, get_db
from main import app
from ml import ask as ask_mod
from ml import sarvam_translate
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

DUMMY_TEST_KEY = "dummy-translate-key-never-real"


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict) -> None:
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


def _make_mock_translate_client(
    captured_calls: list,
    translator_fn=None,
    status_code: int = 200,
    exc=None,
):
    """Build a mock httpx.Client context manager for Sarvam translate calls."""
    mock_client_instance = MagicMock()

    def _post(url, headers=None, json=None):
        captured_calls.append({"url": url, "headers": headers, "json": json})
        if exc is not None:
            raise exc
        mock_resp = MagicMock()
        mock_resp.status_code = status_code
        if status_code == 200:
            inp = (json or {}).get("input", "")
            target = (json or {}).get("target_language_code", "")
            out_text = (
                translator_fn(inp, target)
                if translator_fn is not None
                else f"[{target}] {inp}"
            )
            mock_resp.json.return_value = {"translated_text": out_text}
        else:
            mock_resp.json.return_value = {"error": "upstream error"}
        return mock_resp

    mock_client_instance.post.side_effect = _post
    mock_client_cm = MagicMock()
    mock_client_cm.__enter__.return_value = mock_client_instance
    mock_client_cm.__exit__.return_value = False
    return mock_client_cm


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
        # 1. Unit tests for translate_text: en no-op, hi/kn success, cache hit, chunking, number mismatch
        sarvam_translate.clear_memory()
        calls = []

        # en -> no Sarvam call
        with patch("ml.sarvam_translate.httpx.Client", side_effect=AssertionError("Must not call Sarvam for en")):
            res_en = sarvam_translate.translate_text("Soil moisture is 28%.", "en", api_key=DUMMY_TEST_KEY)
            assert res_en == {"ok": True, "text": "Soil moisture is 28%."}

        # hi and kn success + cache hit
        with patch("ml.sarvam_translate._get_api_key", return_value=DUMMY_TEST_KEY), patch(
            "ml.sarvam_translate.httpx.Client",
            side_effect=lambda **kw: _make_mock_translate_client(calls),
        ):
            res_hi = sarvam_translate.translate_text("Water for 45 minutes.", "hi")
            assert res_hi == {"ok": True, "text": "[hi-IN] Water for 45 minutes."}
            res_kn = sarvam_translate.translate_text("Water for 45 minutes.", "kn")
            assert res_kn == {"ok": True, "text": "[kn-IN] Water for 45 minutes."}
            assert len(calls) == 2
            assert calls[0]["json"]["model"] == sarvam_translate.SARVAM_TRANSLATE_MODEL
            assert calls[0]["json"]["numerals_format"] == "international"
            assert calls[0]["json"]["source_language_code"] == "en-IN"
            assert calls[0]["json"]["target_language_code"] == "hi-IN"
            assert calls[1]["json"]["target_language_code"] == "kn-IN"

            # Cache hit -> no new call
            res_hi_cached = sarvam_translate.translate_text("Water for 45 minutes.", "hi")
            assert res_hi_cached == res_hi
            assert len(calls) == 2
        print("  PASSED: translate_text en no-op, hi/kn success, and cache hit.")

        # Long text (> 1800 chars) chunked at sentence ends
        sarvam_translate.clear_memory()
        chunk_calls = []
        sentence = "Soil moisture is 28 percent today and crop needs water. "  # 56 chars
        long_text = (sentence * 40).strip()  # > 2200 chars
        assert len(long_text) > 1800

        with patch("ml.sarvam_translate._get_api_key", return_value=DUMMY_TEST_KEY), patch(
            "ml.sarvam_translate.httpx.Client",
            side_effect=lambda **kw: _make_mock_translate_client(chunk_calls),
        ):
            res_long = sarvam_translate.translate_text(long_text, "hi")
            assert res_long["ok"] is True
            assert len(chunk_calls) >= 2
            for c in chunk_calls:
                assert len(c["json"]["input"]) <= 1800
        print("  PASSED: long text (>1800 chars) split into <=1800-char sentence chunks.")

        # Number mismatch -> fails and falls back cleanly
        sarvam_translate.clear_memory()
        mismatch_calls = []
        with patch("ml.sarvam_translate._get_api_key", return_value=DUMMY_TEST_KEY), patch(
            "ml.sarvam_translate.httpx.Client",
            side_effect=lambda **kw: _make_mock_translate_client(
                mismatch_calls,
                translator_fn=lambda inp, tgt: "नमी कम है।",  # dropped 28%
            ),
        ):
            res_mismatch = sarvam_translate.translate_text("Moisture is 28%.", "hi")
            assert res_mismatch == {"ok": False, "reason": "number_mismatch"}
        print("  PASSED: number mismatch triggers failure fallback.")

        # 2. Endpoint tests: /fields/{id}/explain and /fields/{id}/ask
        farmer1 = models.Farmer(
            farmer_id="test_trans_f1",
            name="Translate Farmer 1",
            phone="9999999911",
            village="Village 1",
        )
        farmer2 = models.Farmer(
            farmer_id="test_trans_f2",
            name="Translate Farmer 2",
            phone="9999999912",
            village="Village 2",
        )
        db.add_all([farmer1, farmer2])
        db.flush()

        field1 = models.Field(
            farmer_id=farmer1.farmer_id,
            nickname="Translate Plot",
            latitude=17.385,
            longitude=78.4867,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=False,
        )
        db.add(field1)
        db.flush()

        active_farmer = {"obj": farmer1}
        app.dependency_overrides[get_db] = lambda: (yield db)
        app.dependency_overrides[get_current_farmer] = lambda: active_farmer["obj"]
        client = TestClient(app)

        fake_facts = {
            "crop": "Wheat",
            "crop_stage": "vegetative",
            "irrigation_type": "Drip",
            "soil_moisture_percent": 28,
            "reading_age_hours": 1.0,
            "dry_limit_percent": 30,
            "rain_forecast_mm": 0,
            "last_watering": 24,
            "pause_active": False,
            "scheduler_decision": {"block_rule": None, "sessions": []},
        }
        fake_explanation = {
            "action": "water",
            "headline": "Water your field for 45 minutes.",
            "reasons": ["Soil moisture is 28%, below the 30% limit."],
        }

        with patch("routers.fields.get_field_facts_and_explanation", return_value=(fake_facts, fake_explanation)), patch(
            "routers.fields.ask_sarvam",
            return_value={"ok": True, "text": "Water for 45 minutes today."},
        ):
            # Old requests without language -> unchanged, no translate call
            sarvam_translate.clear_memory()
            ask_mod.clear_memory()
            with patch("ml.sarvam_translate.httpx.Client", side_effect=AssertionError("Must not call translate")):
                r_exp_old = client.get(f"/fields/{field1.id}/explain")
                assert r_exp_old.status_code == 200
                b_exp_old = r_exp_old.json()
                assert b_exp_old["headline"] == fake_explanation["headline"]
                assert b_exp_old["reasons"] == fake_explanation["reasons"]
                assert b_exp_old["headline_translated"] is None
                assert b_exp_old["reasons_translated"] is None
                assert b_exp_old["language"] is None

                r_ask_old = client.post(f"/fields/{field1.id}/ask", json={"question": "How long should I water?"})
                assert r_ask_old.status_code == 200
                b_ask_old = r_ask_old.json()
                assert b_ask_old["answer"] == "Water for 45 minutes today."
                assert b_ask_old["answer_translated"] is None
                assert b_ask_old["lines_translated"] is None
                assert b_ask_old["language"] is None
            print("  PASSED: old requests without language behave identically and make no translate call.")

            # hi and kn on /explain and /ask
            sarvam_translate.clear_memory()
            ep_calls = []
            with patch("ml.sarvam_translate._get_api_key", return_value=DUMMY_TEST_KEY), patch(
                "ml.sarvam_translate.httpx.Client",
                side_effect=lambda **kw: _make_mock_translate_client(ep_calls),
            ):
                r_exp_hi = client.get(f"/fields/{field1.id}/explain?language=hi")
                assert r_exp_hi.status_code == 200
                b_exp_hi = r_exp_hi.json()
                assert b_exp_hi["headline"] == fake_explanation["headline"]
                assert b_exp_hi["headline_translated"] == f"[hi-IN] {fake_explanation['headline']}"
                assert b_exp_hi["reasons_translated"] == [f"[hi-IN] {fake_explanation['reasons'][0]}"]
                assert b_exp_hi["language"] == "hi"

                r_ask_kn = client.post(
                    f"/fields/{field1.id}/ask",
                    json={"question": "How long should I water?", "language": "kn"},
                )
                assert r_ask_kn.status_code == 200
                b_ask_kn = r_ask_kn.json()
                assert b_ask_kn["answer"] == "Water for 45 minutes today."
                assert b_ask_kn["answer_translated"] == "[kn-IN] Water for 45 minutes today."
                assert b_ask_kn["lines_translated"] == ["[kn-IN] Water for 45 minutes today."]
                assert b_ask_kn["language"] == "kn"
            print("  PASSED: /explain and /ask return translated fields for hi and kn while keeping English.")

            # Sarvam failure -> endpoint still 200, falls back to English (null translated fields)
            sarvam_translate.clear_memory()
            with patch("ml.sarvam_translate._get_api_key", return_value=DUMMY_TEST_KEY), patch(
                "ml.sarvam_translate.httpx.Client",
                side_effect=lambda **kw: _make_mock_translate_client([], exc=httpx.ReadTimeout("timeout")),
            ):
                r_exp_fail = client.get(f"/fields/{field1.id}/explain?language=hi")
                assert r_exp_fail.status_code == 200
                b_exp_fail = r_exp_fail.json()
                assert b_exp_fail["headline"] == fake_explanation["headline"]
                assert b_exp_fail["headline_translated"] is None
                assert b_exp_fail["reasons_translated"] is None
                assert b_exp_fail["language"] is None

                r_ask_fail = client.post(
                    f"/fields/{field1.id}/ask",
                    json={"question": "How long should I water?", "language": "hi"},
                )
                assert r_ask_fail.status_code == 200
                b_ask_fail = r_ask_fail.json()
                assert b_ask_fail["answer"] == "Water for 45 minutes today."
                assert b_ask_fail["answer_translated"] is None
                assert b_ask_fail["language"] is None
            print("  PASSED: Sarvam timeout/failure falls back to English with 200.")

            # Daily limits -> skip translating and return English (200)
            sarvam_translate.clear_memory()
            limit_calls = []
            with patch.object(sarvam_translate, "MAX_TRANSLATE_CALLS_PER_FARMER_PER_DAY", 1), patch(
                "ml.sarvam_translate._get_api_key", return_value=DUMMY_TEST_KEY
            ), patch(
                "ml.sarvam_translate.httpx.Client",
                side_effect=lambda **kw: _make_mock_translate_client(limit_calls),
            ):
                # /explain translates headline (1 call), then hits limit on reason -> falls back cleanly
                r_lim = client.get(f"/fields/{field1.id}/explain?language=hi")
                assert r_lim.status_code == 200
                assert r_lim.json()["headline_translated"] is None
                assert r_lim.json()["language"] is None
                assert len(limit_calls) == 1
            print("  PASSED: daily limit skips translation and falls back to English.")

    finally:
        sarvam_translate.clear_memory()
        ask_mod.clear_memory()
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
