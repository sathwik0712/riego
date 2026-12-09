"""Tests for text-to-speech endpoint (POST /tts) and Sarvam TTS client.

Uses TestClient with dependency overrides inside a rolled-back savepoint
transaction, patches Sarvam HTTP calls (never makes real Sarvam requests),
and verifies all 9 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_tts.py
"""

import io
import logging
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models
import routers.tts as tts_router_mod
from database import SessionLocal, engine, get_db
from main import app
from ml import sarvam_tts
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

DUMMY_TEST_KEY = "dummy-test-key-never-real-000"


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict) -> None:
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


def _make_mock_client(captured_calls: list, status_code: int = 200, json_data=None, exc=None):
    """Build a mock httpx.Client context manager for Sarvam TTS calls."""
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_resp.json.return_value = json_data if json_data is not None else {"audios": ["UklGRg=="]}
    mock_resp.text = str(json_data or "")

    mock_client_instance = MagicMock()

    def _post(url, headers=None, json=None):
        captured_calls.append({"url": url, "headers": headers, "json": json})
        if exc is not None:
            raise exc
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
        farmer1 = models.Farmer(
            farmer_id="test_tts_f1",
            name="TTS Farmer 1",
            phone="9999999901",
            village="Village 1",
        )
        farmer2 = models.Farmer(
            farmer_id="test_tts_f2",
            name="TTS Farmer 2",
            phone="9999999902",
            village="Village 2",
        )
        db.add_all([farmer1, farmer2])
        db.flush()

        active_farmer = {"obj": farmer1}

        def _override_get_db():
            yield db

        def _override_get_current_farmer():
            return active_farmer["obj"]

        app.dependency_overrides[get_db] = _override_get_db
        client = TestClient(app)

        # 1. 401 without token (before setting get_current_farmer override)
        resp_no_auth = client.post("/tts", json={"text": "Water your field.", "language": "en"})
        assert resp_no_auth.status_code == 401, f"Expected 401, got {resp_no_auth.status_code}"
        print("  PASSED: 401 returned without Bearer token.")

        # Set auth override for remaining tests
        app.dependency_overrides[get_current_farmer] = _override_get_current_farmer

        # 2. 422 for empty text, whitespace-only text, > 400 chars, and unknown language
        for bad_payload in [
            {"text": "", "language": "en"},
            {"text": "   ", "language": "en"},
            {"text": "a" * 401, "language": "en"},
            {"text": "Water your field.", "language": "fr"},
            {"text": "Water your field.", "language": ""},
        ]:
            resp_bad = client.post("/tts", json=bad_payload)
            assert resp_bad.status_code == 422, f"Expected 422 for {bad_payload}, got {resp_bad.status_code}"
        print("  PASSED: 422 returned for empty text, >400 chars, and unknown language.")

        # 3. Success for en, hi, kn (verifying language_code sent to Sarvam) and caching
        tts_router_mod.clear_memory()
        captured = []
        expected_lang_codes = {"en": "en-IN", "hi": "hi-IN", "kn": "kn-IN"}
        sample_texts = {
            "en": "Water your crop tomorrow morning.",
            "hi": "कल सुबह अपनी फसल को पानी दें।",
            "kn": "ನಾಳೆ ಬೆಳಿಗ್ಗೆ ನಿಮ್ಮ ಬೆಳೆಗೆ ನೀರು ಹಾಕಿ.",
        }

        with patch("ml.sarvam_tts._get_api_key", return_value=DUMMY_TEST_KEY), patch(
            "ml.sarvam_tts.httpx.Client",
            side_effect=lambda **kw: _make_mock_client(
                captured,
                status_code=200,
                json_data={"audios": ["bW9ja19hdWRpbw=="]},
            ),
        ):
            for lang, txt in sample_texts.items():
                resp = client.post("/tts", json={"text": f"  {txt}  ", "language": lang})
                assert resp.status_code == 200, f"Expected 200 for {lang}, got {resp.status_code}: {resp.text}"
                body = resp.json()
                assert body == {
                    "audio_base64": "bW9ja19hdWRpbw==",
                    "mime_type": sarvam_tts.SARVAM_TTS_MIME_TYPE,
                    "language": lang,
                    "cached": False,
                }, f"Unexpected response body: {body}"
                assert DUMMY_TEST_KEY not in resp.text

            assert len(captured) == 3
            for i, lang in enumerate(["en", "hi", "kn"]):
                sent_json = captured[i]["json"]
                assert sent_json["language_code"] == expected_lang_codes[lang]
                assert sent_json["model"] == sarvam_tts.SARVAM_TTS_MODEL
                assert sent_json["speaker"] == sarvam_tts.SARVAM_TTS_SPEAKER
                assert sent_json["output_audio_codec"] == sarvam_tts.SARVAM_TTS_CODEC
                assert sent_json["speech_sample_rate"] == sarvam_tts.SARVAM_TTS_SAMPLE_RATE
                assert set(sent_json.keys()) == {
                    "text",
                    "language_code",
                    "model",
                    "speaker",
                    "output_audio_codec",
                    "speech_sample_rate",
                }

            # 4. Second identical request is cached and does not call Sarvam again
            resp_cached = client.post("/tts", json={"text": sample_texts["hi"], "language": "hi"})
            assert resp_cached.status_code == 200
            assert resp_cached.json()["cached"] is True
            assert resp_cached.json()["audio_base64"] == "bW9ja19hdWRpbw=="
            assert len(captured) == 3, "Cache hit must not call Sarvam again"
        print("  PASSED: en/hi/kn success, Sarvam payload verification, and cache hit behavior.")

        # 5. Per-farmer limit, cache hit not counting, and separate count for another farmer
        tts_router_mod.clear_memory()
        captured_limit = []
        with patch.object(tts_router_mod, "MAX_TTS_CALLS_PER_FARMER_PER_DAY", 2), patch.object(
            tts_router_mod, "MAX_TTS_CALLS_PER_DAY_TOTAL", 10
        ), patch("ml.sarvam_tts._get_api_key", return_value=DUMMY_TEST_KEY), patch(
            "ml.sarvam_tts.httpx.Client",
            side_effect=lambda **kw: _make_mock_client(captured_limit),
        ):
            active_farmer["obj"] = farmer1
            r1 = client.post("/tts", json={"text": "First advice", "language": "en"})
            assert r1.status_code == 200
            # Cache hit must not count against limit
            r1_cached = client.post("/tts", json={"text": "First advice", "language": "en"})
            assert r1_cached.status_code == 200 and r1_cached.json()["cached"] is True
            r2 = client.post("/tts", json={"text": "Second advice", "language": "en"})
            assert r2.status_code == 200
            assert len(captured_limit) == 2

            # Third uncached request for farmer1 -> 429
            r3 = client.post("/tts", json={"text": "Third advice", "language": "en"})
            assert r3.status_code == 429
            assert r3.json()["detail"] == "Voice limit reached for today. Try again tomorrow."
            assert len(captured_limit) == 2

            # Cached request still works even at limit
            r1_cached_again = client.post("/tts", json={"text": "First advice", "language": "en"})
            assert r1_cached_again.status_code == 200 and r1_cached_again.json()["cached"] is True

            # Another farmer has their own per-farmer count
            active_farmer["obj"] = farmer2
            r_f2 = client.post("/tts", json={"text": "Farmer two advice", "language": "en"})
            assert r_f2.status_code == 200
            assert len(captured_limit) == 3
        print("  PASSED: per-farmer 429 limit, cache hit not counting, and independent farmer counts.")

        # 6. Total daily limit returns 429
        tts_router_mod.clear_memory()
        captured_total = []
        with patch.object(tts_router_mod, "MAX_TTS_CALLS_PER_FARMER_PER_DAY", 10), patch.object(
            tts_router_mod, "MAX_TTS_CALLS_PER_DAY_TOTAL", 2
        ), patch("ml.sarvam_tts._get_api_key", return_value=DUMMY_TEST_KEY), patch(
            "ml.sarvam_tts.httpx.Client",
            side_effect=lambda **kw: _make_mock_client(captured_total),
        ):
            active_farmer["obj"] = farmer1
            assert client.post("/tts", json={"text": "Total one", "language": "en"}).status_code == 200
            active_farmer["obj"] = farmer2
            assert client.post("/tts", json={"text": "Total two", "language": "en"}).status_code == 200
            r_total_limit = client.post("/tts", json={"text": "Total three", "language": "en"})
            assert r_total_limit.status_code == 429
            assert r_total_limit.json()["detail"] == "Voice limit reached for today. Try again tomorrow."
            assert len(captured_total) == 2
        print("  PASSED: total daily 429 limit.")

        # 7. Sarvam failure / timeout / no audio -> 503, does not count against limits, key never leaked
        tts_router_mod.clear_memory()
        captured_fail = []
        log_stream = io.StringIO()
        handler = logging.StreamHandler(log_stream)
        root_logger = logging.getLogger()
        root_logger.addHandler(handler)
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()

        try:
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf), patch.object(
                tts_router_mod, "MAX_TTS_CALLS_PER_FARMER_PER_DAY", 1
            ), patch("ml.sarvam_tts._get_api_key", return_value=DUMMY_TEST_KEY):
                # 7a. HTTP 500 echoing the key in error body
                with patch(
                    "ml.sarvam_tts.httpx.Client",
                    side_effect=lambda **kw: _make_mock_client(
                        captured_fail,
                        status_code=500,
                        json_data={"error": f"bad key {DUMMY_TEST_KEY}"},
                    ),
                ):
                    r_500 = client.post("/tts", json={"text": "Fail one", "language": "en"})
                    assert r_500.status_code == 503
                    assert r_500.json()["detail"] == "Voice is not available right now."
                    assert DUMMY_TEST_KEY not in r_500.text

                # 7b. Timeout
                with patch(
                    "ml.sarvam_tts.httpx.Client",
                    side_effect=lambda **kw: _make_mock_client(
                        captured_fail,
                        exc=httpx.ReadTimeout("timed out"),
                    ),
                ):
                    r_timeout = client.post("/tts", json={"text": "Fail two", "language": "en"})
                    assert r_timeout.status_code == 503
                    assert r_timeout.json()["detail"] == "Voice is not available right now."
                    assert DUMMY_TEST_KEY not in r_timeout.text

                # 7c. Empty audios list
                with patch(
                    "ml.sarvam_tts.httpx.Client",
                    side_effect=lambda **kw: _make_mock_client(
                        captured_fail,
                        status_code=200,
                        json_data={"audios": []},
                    ),
                ):
                    r_empty_audio = client.post("/tts", json={"text": "Fail three", "language": "en"})
                    assert r_empty_audio.status_code == 503
                    assert r_empty_audio.json()["detail"] == "Voice is not available right now."

                # 7d. After 3 failures, farmer limit (1) was NOT consumed, so a valid call succeeds
                with patch(
                    "ml.sarvam_tts.httpx.Client",
                    side_effect=lambda **kw: _make_mock_client(captured_fail),
                ):
                    r_ok_after_fail = client.post("/tts", json={"text": "Now works", "language": "en"})
                    assert r_ok_after_fail.status_code == 200
        finally:
            root_logger.removeHandler(handler)

        combined_logs = log_stream.getvalue() + stdout_buf.getvalue() + stderr_buf.getvalue()
        assert DUMMY_TEST_KEY not in combined_logs, "API key appeared in logs or output"
        print("  PASSED: 503 on failure/timeout/no-audio, limits not consumed, and key never logged/returned.")

    finally:
        tts_router_mod.clear_memory()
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
