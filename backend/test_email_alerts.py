"""Tests for Brevo supervisor email alerts, caps, templates, and /fields/{id}/supervisors.

Uses TestClient with dependency overrides inside a rolled-back savepoint
transaction, patches httpx.Client / network calls (never calls real Brevo),
and verifies all 13 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_email_alerts.py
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
import services.email_alerts as email_service  # noqa: E402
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
    ("supervisor_emails", models.SupervisorEmail),
    ("email_log", models.EmailLog),
]

FAKE_BREVO_KEY = "test-secret-brevo-key-never-log"
FAKE_SENDER = "alerts@riego.example"


def count_rows(db: Session) -> dict:
    return {name: db.query(model).count() for name, model in ALL_TABLES}


def print_counts(label: str, counts: dict) -> None:
    print(f"\n>>> {label} <<<")
    for name, _ in ALL_TABLES:
        print(f"  {name:<22}: {counts[name]}")


def _mock_httpx_client(status_code: int = 201, json_payload=None, json_exc=None):
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    if json_exc is not None:
        mock_resp.json.side_effect = json_exc
    else:
        mock_resp.json.return_value = json_payload if json_payload is not None else {"messageId": "m1"}

    mock_client = MagicMock()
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
        # 1. Seed farmers and fields
        farmer1 = models.Farmer(
            farmer_id="f_em_1",
            name="Farmer One",
            phone="9876600001",
            village="V1",
            preferred_language="en",
            sms_enabled=False,
        )
        farmer2 = models.Farmer(
            farmer_id="f_em_2",
            name="Farmer Two",
            phone="9876600002",
            village="V2",
            preferred_language="en",
            sms_enabled=False,
        )
        db.add_all([farmer1, farmer2])
        db.flush()

        field1 = models.Field(
            farmer_id=farmer1.farmer_id,
            nickname="Mango Plot",
            latitude=12.97,
            longitude=77.59,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="DEV-EM-1",
        )
        field2 = models.Field(
            farmer_id=farmer2.farmer_id,
            nickname="Other Plot",
            latitude=12.97,
            longitude=77.59,
            area=1.0,
            area_unit="acres",
            crop="Wheat",
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="DEV-EM-2",
        )
        db.add_all([field1, field2])
        db.flush()

        # 2. Supervisor CRUD endpoints + 401/404/409/422 + max 3
        app.dependency_overrides[get_db] = lambda: db
        client = TestClient(app)

        assert client.get(f"/fields/{field1.id}/supervisors").status_code == 401

        app.dependency_overrides[get_current_farmer] = lambda: farmer1
        assert client.get(f"/fields/{field1.id}/supervisors").json() == []

        # Invalid email -> 422
        assert client.post(f"/fields/{field1.id}/supervisors", json={"email": "not-an-email"}).status_code == 422

        # Add 3 valid supervisors (trimmed & lowercased)
        r1 = client.post(f"/fields/{field1.id}/supervisors", json={"email": "  Sup1@Example.com "})
        assert r1.status_code == 201
        assert r1.json()["email"] == "sup1@example.com"

        # Duplicate -> 409
        r_dup = client.post(f"/fields/{field1.id}/supervisors", json={"email": "SUP1@example.com"})
        assert r_dup.status_code == 409

        r2 = client.post(f"/fields/{field1.id}/supervisors", json={"email": "sup2@example.com"})
        assert r2.status_code == 201
        r3 = client.post(f"/fields/{field1.id}/supervisors", json={"email": "sup3@example.com"})
        assert r3.status_code == 201

        # 4th -> 422
        r4 = client.post(f"/fields/{field1.id}/supervisors", json={"email": "sup4@example.com"})
        assert r4.status_code == 422

        # List shows 3
        listed = client.get(f"/fields/{field1.id}/supervisors").json()
        assert len(listed) == 3

        # Delete 3rd so field1 has 2 supervisors
        r_del = client.delete(f"/fields/{field1.id}/supervisors/{r3.json()['id']}")
        assert r_del.status_code == 200
        assert len(client.get(f"/fields/{field1.id}/supervisors").json()) == 2

        # Other farmer's field -> 404
        assert client.get(f"/fields/{field2.id}/supervisors").status_code == 404
        assert client.post(f"/fields/{field2.id}/supervisors", json={"email": "x@example.com"}).status_code == 404
        assert client.delete(f"/fields/{field2.id}/supervisors/{r1.json()['id']}").status_code == 404

        # Add supervisor to field2 (as farmer2) to verify isolation
        app.dependency_overrides[get_current_farmer] = lambda: farmer2
        assert client.post(f"/fields/{field2.id}/supervisors", json={"email": "other@example.com"}).status_code == 201
        print("  PASSED: supervisor CRUD endpoints, validation, 409 duplicate, max 3, and 404 ownership.")

        # 3. Missing key skips silently
        with patch.object(email_service, "_get_brevo_config", return_value=None):
            assert email_service.send_email("sup1@example.com", "Subj", "Body") is False
            assert email_service.send_alert_emails_for_field(
                db, field1.id, "very_dry", "Mango Plot", 1, "Msg", "Act"
            ) == 0
        print("  PASSED: missing BREVO config skips silently.")

        # 4. Failure logging (status + short reason, masked email, key redacted, non-JSON)
        buf = io.StringIO()
        with redirect_stdout(buf):
            cm_err, _ = _mock_httpx_client(
                status_code=400,
                json_payload={"message": f"Invalid key {FAKE_BREVO_KEY}"},
            )
            with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
                 patch("services.email_alerts.httpx.Client", return_value=cm_err):
                assert email_service.send_email("secret.user@example.com", "Subj", "Body") is False

            cm_nonjson, _ = _mock_httpx_client(status_code=502, json_exc=ValueError("bad"))
            with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
                 patch("services.email_alerts.httpx.Client", return_value=cm_nonjson):
                assert email_service.send_email("secret.user@example.com", "Subj", "Body") is False

        logged = buf.getvalue()
        assert FAKE_BREVO_KEY not in logged
        assert "secret.user@example.com" not in logged
        assert "s***@example.com" in logged
        assert "status=400" in logged
        assert "status=502, reason=non-JSON response" in logged
        print("  PASSED: error logs mask email, redact key, and handle non-JSON safely.")

        # 5. Emails sent for all 4 types to field1 supervisors only; not sent for heavy_rain/session_due
        now_utc = datetime.now(timezone.utc)
        cm_ok, mock_client = _mock_httpx_client(201, {"messageId": "ok-1"})
        with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
             patch("services.email_alerts.httpx.Client", return_value=cm_ok):
            for atype in ("very_dry", "sensor_offline", "over_watering", "drought_risk"):
                sent = email_service.send_alert_emails_for_field(
                    db,
                    field_id=field1.id,
                    alert_type=atype,
                    field_name="Mango Plot",
                    alert_id=None,
                    message=f"Msg {atype}",
                    action=f"Act {atype}",
                    created_at=now_utc,
                    now_utc=now_utc,
                )
                assert sent == 2, f"Expected 2 emails for {atype}, got {sent}"
            assert mock_client.post.call_count == 8

            # Verify payload shape & no links
            last_call = mock_client.post.call_args
            assert last_call.kwargs["headers"] == {"api-key": FAKE_BREVO_KEY}
            payload = last_call.kwargs["json"]
            assert payload["sender"] == {"name": "Riego", "email": FAKE_SENDER}
            assert payload["subject"].startswith("Riego alert: Mango Plot - ")
            assert "http://" not in payload["textContent"] and "https://" not in payload["textContent"]
            assert "This is an automatic message from Riego." in payload["textContent"]
            assert "IST" in payload["textContent"]

            # Unsupported types send 0
            for skipped in ("heavy_rain", "session_due"):
                assert email_service.send_alert_emails_for_field(
                    db, field1.id, skipped, "Mango Plot", None, "M", "A", now_utc=now_utc
                ) == 0
            assert mock_client.post.call_count == 8
        print("  PASSED: sends for the 4 alert types to field1 supervisors only; skips heavy_rain/session_due.")

        # 6. Failed send does NOT use the cap, and cap of 20 per address is enforced
        cm_fail, _ = _mock_httpx_client(500, {"message": "temporary error"})
        with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
             patch("services.email_alerts.httpx.Client", return_value=cm_fail):
            assert email_service.send_alert_emails_for_field(
                db, field1.id, "very_dry", "Mango Plot", None, "M", "A", now_utc=now_utc
            ) == 0

        # sup1@example.com currently has 4 ok=True rows; add 16 more -> 20 total
        for _ in range(16):
            db.add(models.EmailLog(field_id=field1.id, to_email="sup1@example.com", ok=True, sent_at=now_utc))
        db.flush()

        cm_ok2, mock_client2 = _mock_httpx_client(201)
        with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
             patch("services.email_alerts.httpx.Client", return_value=cm_ok2):
            # Only sup2@example.com should receive this (sup1 is at 20/20 cap)
            sent_capped = email_service.send_alert_emails_for_field(
                db, field1.id, "very_dry", "Mango Plot", None, "M", "A", now_utc=now_utc
            )
            assert sent_capped == 1
            assert mock_client2.post.call_count == 1
            assert mock_client2.post.call_args.kwargs["json"]["to"] == [{"email": "sup2@example.com"}]
        print("  PASSED: failed sends do not use cap; 20/day cap per address enforced.")

        # 7. No duplicate email on second sync + independent dispatch
        fake_facts = {
            "field_name": "Mango Plot",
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
             patch("services.alerts._dispatch_push_async") as mock_push, \
             patch("services.alerts._dispatch_sms_async") as mock_sms, \
             patch("services.alerts._dispatch_email_async") as mock_email:
            res1 = sync_alerts_for_field(db, field1, now=now_utc)
            assert res1["created"] == ["very_dry"]
            assert mock_push.call_count == 1
            assert mock_sms.call_count == 1
            assert mock_email.call_count == 1

            res2 = sync_alerts_for_field(db, field1, now=now_utc + timedelta(minutes=5))
            assert res2["created"] == []
            assert mock_push.call_count == 1
            assert mock_sms.call_count == 1
            assert mock_email.call_count == 1
        print("  PASSED: sync_alerts_for_field dispatches push/SMS/email once on creation, 0 on second sync.")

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
        print("\nAll 13 table counts match baseline (0 changes).")
    finally:
        db_final.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
