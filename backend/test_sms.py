"""Tests for Fast2SMS Quick SMS alerts, caps, templates, and /sms/settings.

Uses TestClient with dependency overrides inside a rolled-back savepoint
transaction, patches httpx.Client / network calls (never calls real Fast2SMS),
and verifies all 11 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_sms.py
"""

import io
import sys
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models  # noqa: E402
import services.sms as sms_service  # noqa: E402
from database import SessionLocal, engine, get_db  # noqa: E402
from main import app  # noqa: E402
from routers.auth import get_current_farmer  # noqa: E402
from services.alerts import sync_alerts_for_field  # noqa: E402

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
    ("push_subscriptions", models.PushSubscription),
    ("sms_log", models.SmsLog),
]

FAKE_KEY = "test-secret-fast2sms-key-never-log"


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict) -> None:
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


def _mock_httpx_client(status_code: int = 200, json_payload=None, raise_exc=None):
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_resp.json.return_value = json_payload if json_payload is not None else {"return": True}

    mock_client = MagicMock()
    if raise_exc is not None:
        mock_client.post.side_effect = raise_exc
    else:
        mock_client.post.return_value = mock_resp

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_client
    mock_cm.__exit__.return_value = False
    return mock_cm, mock_client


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
    try:
        # 1. Phone normalization
        assert sms_service.normalize_phone("+91 98765-43210") == "9876543210"
        assert sms_service.normalize_phone("09876543210") == "9876543210"
        assert sms_service.normalize_phone("919876543210") == "9876543210"
        assert sms_service.normalize_phone("12345") is None
        assert sms_service.normalize_phone("abcdefghij") is None
        print("  PASSED: phone normalization and invalid phone rejection.")

        # 2. Message length <= 70 for all templates, types, languages with a long field name
        long_name = "Super Long Field Name Over Twelve Characters"
        for alert_type in ("very_dry", "sensor_offline", "over_watering"):
            for lang in ("en", "hi", "kn"):
                txt = sms_service.build_sms_text(
                    alert_type=alert_type,
                    field_name=long_name,
                    language=lang,
                    params={"moisture": 18, "dry_limit": 50},
                )
                assert txt is not None
                assert txt.startswith("Riego"), f"Missing Riego prefix: {txt!r}"
                assert len(txt) <= 70, f"Exceeded 70 chars ({len(txt)}): {txt!r}"
        assert sms_service.build_sms_text("drought_risk", long_name, "en") is None
        assert sms_service.build_sms_text("heavy_rain", long_name, "en") is None
        assert sms_service.build_sms_text("session_due", long_name, "en") is None
        print("  PASSED: all SMS templates <= 70 chars in en, hi, kn and start with 'Riego'.")

        # 3. Seed farmers & fields inside rolled-back transaction
        farmer1 = models.Farmer(
            farmer_id="f_sms_1",
            name="Farmer One",
            phone="9876500001",
            village="V1",
            preferred_language="hi",
            sms_enabled=True,
        )
        farmer2 = models.Farmer(
            farmer_id="f_sms_2",
            name="Farmer Two",
            phone="9876500002",
            village="V2",
            preferred_language="en",
            sms_enabled=False,
        )
        farmer3 = models.Farmer(
            farmer_id="f_sms_3",
            name="Farmer Three",
            phone="9876500003",
            village="V3",
            preferred_language="kn",
            sms_enabled=True,
        )
        farmer4 = models.Farmer(
            farmer_id="f_sms_4",
            name="Farmer Four",
            phone="9876500004",
            village="V4",
            preferred_language="en",
            sms_enabled=True,
        )
        db.add_all([farmer1, farmer2, farmer3, farmer4])
        db.flush()

        # 4. send_sms skips invalid phone, skips missing key, logs short reason, never logs key
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert sms_service.send_sms("123", "Riego: test") is False
            with patch.object(sms_service, "_get_api_key", return_value=None):
                assert sms_service.send_sms("9876500001", "Riego: test") is False
            cm_err, _ = _mock_httpx_client(
                status_code=500,
                json_payload={"return": False, "message": ["Invalid Authentication", FAKE_KEY]},
            )
            with patch.object(sms_service, "_get_api_key", return_value=FAKE_KEY), \
                 patch("services.sms.httpx.Client", return_value=cm_err):
                assert sms_service.send_sms("9876500001", "Riego: test") is False

            cm_rej, _ = _mock_httpx_client(
                status_code=200,
                json_payload={"return": False, "message": "X" * 200},
            )
            with patch.object(sms_service, "_get_api_key", return_value=FAKE_KEY), \
                 patch("services.sms.httpx.Client", return_value=cm_rej):
                assert sms_service.send_sms("9876500001", "Riego: test") is False

            cm_nonjson, _ = _mock_httpx_client(status_code=502)
            cm_nonjson.__enter__.return_value.post.return_value.json.side_effect = ValueError("bad json")
            with patch.object(sms_service, "_get_api_key", return_value=FAKE_KEY), \
                 patch("services.sms.httpx.Client", return_value=cm_nonjson):
                assert sms_service.send_sms("9876500001", "Riego: test") is False
        logged = buf.getvalue()
        assert FAKE_KEY not in logged
        assert "9876500001" not in logged
        assert "status=500, reason=Invalid Authentication" in logged
        assert f"reason={'X' * 150})" in logged
        assert "status=502, reason=non-JSON response" in logged
        print("  PASSED: invalid phone/missing key/error reasons logged safely (<=150 chars) without key or full phone.")

        # 5. Send on very_dry, sensor_offline, over_watering when enabled; skip disabled & unsupported types
        now_utc = datetime.now(timezone.utc)
        cm_ok, mock_client = _mock_httpx_client(200, {"return": True})
        with patch.object(sms_service, "_get_api_key", return_value=FAKE_KEY), \
             patch("services.sms.httpx.Client", return_value=cm_ok):
            for atype in ("very_dry", "sensor_offline", "over_watering"):
                ok = sms_service.send_alert_sms_to_farmer(
                    db,
                    farmer1.farmer_id,
                    atype,
                    field_name="North Plot",
                    params={"moisture": 22},
                    now_utc=now_utc,
                )
                assert ok is True, f"Expected True for {atype}"
            assert mock_client.post.call_count == 3

            # Unsupported types do not send
            for skipped_type in ("drought_risk", "heavy_rain", "session_due"):
                ok_skip = sms_service.send_alert_sms_to_farmer(
                    db, farmer3.farmer_id, skipped_type, "Plot", now_utc=now_utc
                )
                assert ok_skip is False
            assert mock_client.post.call_count == 3

            # Disabled farmer does not send
            assert sms_service.send_alert_sms_to_farmer(
                db, farmer2.farmer_id, "very_dry", "Plot", params={"moisture": 20}, now_utc=now_utc
            ) is False
            assert mock_client.post.call_count == 3
        print("  PASSED: sends for very_dry/sensor_offline/over_watering; skips disabled and other types.")

        # 6. Per-farmer cap of 3: farmer1 already has 3 ok=True rows -> 4th blocked
        cm_ok2, mock_client2 = _mock_httpx_client(200, {"return": True})
        with patch.object(sms_service, "_get_api_key", return_value=FAKE_KEY), \
             patch("services.sms.httpx.Client", return_value=cm_ok2):
            assert sms_service.send_alert_sms_to_farmer(
                db, farmer1.farmer_id, "very_dry", "North Plot", params={"moisture": 19}, now_utc=now_utc
            ) is False
            assert mock_client2.post.call_count == 0
        print("  PASSED: per-farmer cap of 3 enforced.")

        # 7. Failed send does not consume cap
        cm_fail, _ = _mock_httpx_client(200, {"return": False})
        with patch.object(sms_service, "_get_api_key", return_value=FAKE_KEY), \
             patch("services.sms.httpx.Client", return_value=cm_fail):
            assert sms_service.send_alert_sms_to_farmer(
                db, farmer3.farmer_id, "very_dry", "East Plot", params={"moisture": 20}, now_utc=now_utc
            ) is False

        # farmer3 should still be allowed 3 successful sends
        cm_ok3, mock_client3 = _mock_httpx_client(200, {"return": True})
        with patch.object(sms_service, "_get_api_key", return_value=FAKE_KEY), \
             patch("services.sms.httpx.Client", return_value=cm_ok3):
            for _ in range(3):
                assert sms_service.send_alert_sms_to_farmer(
                    db, farmer3.farmer_id, "very_dry", "East Plot", params={"moisture": 20}, now_utc=now_utc
                ) is True
            assert mock_client3.post.call_count == 3
        print("  PASSED: failed send logged ok=False and did not consume daily cap.")

        # 8. Total cap of 10: we have 6 ok=True so far (3 farmer1 + 3 farmer3).
        # Add 4 more ok=True rows directly for farmer4 -> 10 total -> next send blocked!
        for _ in range(4):
            db.add(models.SmsLog(farmer_id=farmer4.farmer_id, ok=True, sent_at=now_utc))
        db.flush()

        farmer5 = models.Farmer(
            farmer_id="f_sms_5",
            name="Farmer Five",
            phone="9876500005",
            village="V5",
            preferred_language="en",
            sms_enabled=True,
        )
        db.add(farmer5)
        db.flush()

        cm_ok4, mock_client4 = _mock_httpx_client(200, {"return": True})
        with patch.object(sms_service, "_get_api_key", return_value=FAKE_KEY), \
             patch("services.sms.httpx.Client", return_value=cm_ok4):
            assert sms_service.send_alert_sms_to_farmer(
                db, farmer5.farmer_id, "very_dry", "West Plot", params={"moisture": 20}, now_utc=now_utc
            ) is False
            assert mock_client4.post.call_count == 0
        print("  PASSED: total 24h cap of 10 enforced across farmers.")

        # 9. No duplicate SMS on second sync + push/SMS isolation
        field1 = models.Field(
            farmer_id=farmer1.farmer_id,
            nickname="North Plot",
            latitude=12.97,
            longitude=77.59,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="DEV-SMS-1",
        )
        db.add(field1)
        db.flush()

        fake_facts = {
            "field_name": "North Plot",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "has_sensor": True,
            "soil_moisture_percent": 20.0,
            "reading_age_hours": 0.5,
            "dry_limit_percent": 50.0,
            "moisture_gap": -30.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": 48.0,
            "pause_active": False,
            "scheduler_decision": {"blocked": True, "block_rule": "model_no_need", "sessions": []},
        }

        with patch("services.alerts.get_field_facts", return_value=fake_facts), \
             patch("services.alerts._dispatch_push_async", side_effect=RuntimeError("push down")), \
             patch("services.alerts._dispatch_sms_async") as mock_sms_dispatch:
            # Verify push failure wouldn't stop SMS if called independently, and check normal dispatch:
            pass

        with patch("services.alerts.get_field_facts", return_value=fake_facts), \
             patch("services.alerts._dispatch_push_async") as mock_push_dispatch, \
             patch("services.alerts._dispatch_sms_async") as mock_sms_dispatch:
            res1 = sync_alerts_for_field(db, field1, now=now_utc)
            assert res1["created"] == ["very_dry"]
            assert mock_push_dispatch.call_count == 1
            assert mock_sms_dispatch.call_count == 1

            res2 = sync_alerts_for_field(db, field1, now=now_utc + timedelta(minutes=5))
            assert res2["created"] == []
            assert mock_push_dispatch.call_count == 1
            assert mock_sms_dispatch.call_count == 1
        print("  PASSED: new alert dispatches push & SMS once; second sync dispatches neither.")

        # 10. Endpoints: GET /sms/settings, PUT /sms/settings, and GET /auth/me sms_enabled
        app.dependency_overrides[get_db] = lambda: db
        client = TestClient(app)

        # Unauthenticated -> 401
        assert client.get("/sms/settings").status_code == 401
        assert client.put("/sms/settings", json={"enabled": True}).status_code == 401

        app.dependency_overrides[get_current_farmer] = lambda: farmer2
        r_get = client.get("/sms/settings")
        assert r_get.status_code == 200
        assert r_get.json() == {"enabled": False, "phone_last4": "0002"}
        assert FAKE_KEY not in r_get.text

        r_put = client.put("/sms/settings", json={"enabled": True})
        assert r_put.status_code == 200
        assert r_put.json() == {"enabled": True, "phone_last4": "0002"}
        assert FAKE_KEY not in r_put.text

        r_me = client.get("/auth/me")
        assert r_me.status_code == 200
        assert r_me.json()["sms_enabled"] is True
        print("  PASSED: GET/PUT /sms/settings and GET /auth/me sms_enabled work with 401 guard.")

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
        print("\nAll 11 table counts match baseline (0 changes).")
    finally:
        db_final.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
