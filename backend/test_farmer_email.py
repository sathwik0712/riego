"""Tests for optional farmer email (signup, /farmer/email, /auth/me, and alert delivery).

Uses TestClient with dependency overrides inside a rolled-back savepoint
transaction, patches httpx.Client / network calls (never calls real Brevo),
and verifies all 13 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_farmer_email.py
"""

import io
import sys
from contextlib import redirect_stdout
from datetime import datetime, timezone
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


def _mock_httpx_client(status_code: int = 201, json_payload=None):
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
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
        app.dependency_overrides[get_db] = lambda: db
        client = TestClient(app)

        # 1. Sign-up with valid email saves it (trimmed + lowercased)
        r_valid = client.post("/auth/signup", json={
            "name": "Asha Devi",
            "phone": "9111100001",
            "village": "Kolar",
            "preferred_language": "en",
            "email": "  Asha.Farmer@Example.COM ",
        })
        assert r_valid.status_code == 201, r_valid.text
        d_valid = r_valid.json()
        assert d_valid["email"] == "asha.farmer@example.com"
        assert d_valid["email_saved"] is True
        assert "sms_enabled" in d_valid

        # 2. Sign-up without email works and stays null
        r_no = client.post("/auth/signup", json={
            "name": "Babu Rao",
            "phone": "9111100002",
            "village": "Mandya",
        })
        assert r_no.status_code == 201, r_no.text
        assert r_no.json()["email"] is None

        # 3. Sign-up with invalid email still signs up, email_saved=False
        r_bad = client.post("/auth/signup", json={
            "name": "Chandra",
            "phone": "9111100003",
            "village": "Hassan",
            "email": "not-an-email",
        })
        assert r_bad.status_code == 201, r_bad.text
        d_bad = r_bad.json()
        assert d_bad["email"] is None
        assert d_bad["email_saved"] is False
        print("  PASSED: signup valid email, omitted email, and invalid email (non-blocking) behave correctly.")

        farmer_a = db.query(models.Farmer).filter(models.Farmer.phone == "9111100001").first()
        farmer_b = db.query(models.Farmer).filter(models.Farmer.phone == "9111100002").first()

        # 4. GET/PUT /farmer/email and GET /auth/me
        assert client.get("/farmer/email").status_code == 401
        assert client.put("/farmer/email", json={"email": "x@example.com"}).status_code == 401

        app.dependency_overrides[get_current_farmer] = lambda: farmer_b
        assert client.get("/farmer/email").json() == {"email": None}
        assert client.put("/farmer/email", json={"email": "bad-email"}).status_code == 422

        r_set = client.put("/farmer/email", json={"email": "  Babu@Example.COM "})
        assert r_set.status_code == 200
        assert r_set.json() == {"email": "babu@example.com"}
        assert client.get("/farmer/email").json() == {"email": "babu@example.com"}

        r_me = client.get("/auth/me")
        assert r_me.status_code == 200
        assert r_me.json()["email"] == "babu@example.com"
        assert "sms_enabled" in r_me.json()

        r_clear = client.put("/farmer/email", json={"email": None})
        assert r_clear.status_code == 200
        assert r_clear.json() == {"email": None}
        assert client.get("/farmer/email").json() == {"email": None}
        print("  PASSED: GET/PUT /farmer/email and GET /auth/me include/update/clear email cleanly.")

        # 5. Alert email delivery: farmer email, dedup with supervisor, no-email/no-sup, isolation, masking
        field_a = models.Field(
            farmer_id=farmer_a.farmer_id,
            nickname="Plot A",
            latitude=12.97,
            longitude=77.59,
            area=2.0,
            area_unit="acres",
            crop="Wheat",
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="DEV-FE-A",
        )
        field_b = models.Field(
            farmer_id=farmer_b.farmer_id,
            nickname="Plot B",
            latitude=12.97,
            longitude=77.59,
            area=1.0,
            area_unit="acres",
            crop="Wheat",
            soil_type="Loamy",
            water_source="Borewell",
            irrigation_method="Drip",
            has_sensor=True,
            device_id="DEV-FE-B",
        )
        db.add_all([field_a, field_b])
        db.flush()

        now_utc = datetime.now(timezone.utc)

        # Field B has no farmer email and no supervisors -> sends 0
        cm_none, mock_none = _mock_httpx_client(201)
        with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
             patch("services.email_alerts.httpx.Client", return_value=cm_none):
            assert email_service.send_alert_emails_for_field(
                db, field_b.id, "very_dry", "Plot B", None, "Msg", "Act", now_utc=now_utc
            ) == 0
            assert mock_none.post.call_count == 0
        print("  PASSED: field with no owner email and no supervisors sends nothing (another farmer's email not used).")

        # Field A has owner email asha.farmer@example.com -> sends 1 email
        cm_one, mock_one = _mock_httpx_client(201)
        with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
             patch("services.email_alerts.httpx.Client", return_value=cm_one):
            sent = email_service.send_alert_emails_for_field(
                db, field_a.id, "very_dry", "Plot A", None, "Msg", "Act", now_utc=now_utc
            )
            assert sent == 1
            assert mock_one.post.call_count == 1
            assert mock_one.post.call_args.kwargs["json"]["to"] == [{"email": "asha.farmer@example.com"}]

        # Add supervisor with same email as farmer_a -> still only 1 email sent
        db.add(models.SupervisorEmail(field_id=field_a.id, email="asha.farmer@example.com"))
        db.flush()

        cm_dedup, mock_dedup = _mock_httpx_client(201)
        with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
             patch("services.email_alerts.httpx.Client", return_value=cm_dedup):
            sent_dedup = email_service.send_alert_emails_for_field(
                db, field_a.id, "very_dry", "Plot A", None, "Msg", "Act", now_utc=now_utc
            )
            assert sent_dedup == 1
            assert mock_dedup.post.call_count == 1
        print("  PASSED: farmer email receives alert, and duplicate supervisor+farmer email receives only 1 email.")

        # Error log masks farmer email and never leaks full address
        buf = io.StringIO()
        with redirect_stdout(buf):
            cm_err, _ = _mock_httpx_client(500, {"message": "server fail"})
            with patch.object(email_service, "_get_brevo_config", return_value=(FAKE_BREVO_KEY, FAKE_SENDER)), \
                 patch("services.email_alerts.httpx.Client", return_value=cm_err):
                email_service.send_alert_emails_for_field(
                    db, field_a.id, "very_dry", "Plot A", None, "Msg", "Act", now_utc=now_utc
                )
        logged = buf.getvalue()
        assert "asha.farmer@example.com" not in logged
        assert "a***@example.com" in logged
        print("  PASSED: farmer email is masked in logs.")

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
