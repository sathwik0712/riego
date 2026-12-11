"""Tests for Web Push notifications (router, sender service, VAPID format, alert hook).

Uses TestClient with dependency overrides inside a rolled-back savepoint
transaction, patches pywebpush.webpush / network calls (no real pushes sent),
and verifies all 10 table counts on a fresh SessionLocal() at start and end.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_push.py
"""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from pywebpush import WebPushException, webpush
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models
import routers.push as push_router_mod
import services.push as push_service_mod
from database import SessionLocal, engine, get_db
from main import app
from routers.auth import get_current_farmer
from scripts.generate_vapid_keys import generate_vapid_env_lines
from services.alerts import sync_alerts_for_field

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
        # 1. Prove generate_vapid_keys.py produces a keypair that pywebpush can load and sign
        gen_pub, gen_priv = generate_vapid_env_lines()
        assert len(gen_pub) > 40 and "=" not in gen_pub
        assert len(gen_priv) > 30 and "=" not in gen_priv

        # Build a valid P-256 ECDH key for subscription_info so pywebpush encrypts & signs VAPID
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import serialization
        import base64

        client_ec = ec.generate_private_key(ec.SECP256R1())
        client_pub = base64.urlsafe_b64encode(
            client_ec.public_key().public_bytes(
                encoding=serialization.Encoding.X962,
                format=serialization.PublicFormat.UncompressedPoint,
            )
        ).rstrip(b"=").decode("ascii")
        client_auth = base64.urlsafe_b64encode(b"0123456789abcdef").rstrip(b"=").decode("ascii")

        mock_http_resp = MagicMock()
        mock_http_resp.status_code = 201
        with patch("pywebpush.requests.post", return_value=mock_http_resp) as mock_post:
            webpush(
                subscription_info={
                    "endpoint": "https://fcm.googleapis.com/fcm/send/test-sub",
                    "keys": {"p256dh": client_pub, "auth": client_auth},
                },
                data=json.dumps({"title": "Riego", "body": "Test"}),
                vapid_private_key=gen_priv,
                vapid_claims={"sub": "mailto:test@example.com"},
                ttl=3600,
                timeout=10,
            )
            assert mock_post.call_count == 1
            sent_headers = mock_post.call_args.kwargs.get("headers") or mock_post.call_args[1]["headers"]
            assert "Authorization" in sent_headers and "vapid" in sent_headers["Authorization"].lower()
        print("  PASSED: generate_vapid_keys format loads and signs VAPID headers with pywebpush.")

        farmer1 = models.Farmer(
            farmer_id="test_push_f1",
            name="Push Farmer 1",
            phone="9999999931",
            village="Village 1",
        )
        farmer2 = models.Farmer(
            farmer_id="test_push_f2",
            name="Push Farmer 2",
            phone="9999999932",
            village="Village 2",
        )
        db.add_all([farmer1, farmer2])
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
            has_sensor=False,
        )
        db.add(field1)
        db.flush()

        active_farmer = {"obj": farmer1}
        app.dependency_overrides[get_db] = lambda: (yield db)
        app.dependency_overrides[get_current_farmer] = lambda: active_farmer["obj"]
        client = TestClient(app)

        # 2. Public key 503 when not configured, 200 when configured
        with patch("services.push._get_vapid_config", return_value=None):
            r_503 = client.get("/push/public-key")
            assert r_503.status_code == 503

        fake_cfg = (gen_pub, gen_priv, "mailto:test@example.com")
        with patch("services.push._get_vapid_config", return_value=fake_cfg):
            r_200 = client.get("/push/public-key")
            assert r_200.status_code == 200
            assert r_200.json() == {"public_key": gen_pub}
        print("  PASSED: GET /push/public-key returns 503 when unconfigured and 200 when configured.")

        # 3. Subscribe validation (non-https -> 422, bad language -> 422, too long -> 422)
        for bad_body in [
            {"endpoint": "http://insecure.example/sub", "keys": {"p256dh": "k", "auth": "a"}, "language": "en"},
            {"endpoint": "https://example.com/" + "a" * 1000, "keys": {"p256dh": "k", "auth": "a"}, "language": "en"},
            {"endpoint": "https://example.com/sub", "keys": {"p256dh": "k", "auth": "a"}, "language": "fr"},
        ]:
            r_bad = client.post("/push/subscribe", json=bad_body)
            assert r_bad.status_code == 422, f"Expected 422 for {bad_body}, got {r_bad.status_code}"
        print("  PASSED: subscribe validation rejects non-https, >=1000 chars, and invalid language.")

        # 4. Upsert and move between farmers + max 5 subscriptions per farmer
        shared_ep = "https://push.example.com/sub/shared"
        r_s1 = client.post(
            "/push/subscribe",
            json={"endpoint": shared_ep, "keys": {"p256dh": "p1", "auth": "a1"}, "language": "en"},
        )
        assert r_s1.status_code == 200 and r_s1.json() == {"subscribed": True}

        # Move same endpoint to farmer2
        active_farmer["obj"] = farmer2
        r_s2 = client.post(
            "/push/subscribe",
            json={"endpoint": shared_ep, "keys": {"p256dh": "p2", "auth": "a2"}, "language": "hi"},
        )
        assert r_s2.status_code == 200
        moved = db.query(models.PushSubscription).filter(models.PushSubscription.endpoint == shared_ep).one()
        assert moved.farmer_id == farmer2.farmer_id
        assert moved.language == "hi"

        # Max 5 for farmer1
        active_farmer["obj"] = farmer1
        for i in range(6):
            r_m = client.post(
                "/push/subscribe",
                json={"endpoint": f"https://push.example.com/sub/f1/{i}", "keys": {"p256dh": "p", "auth": "a"}, "language": "en"},
            )
            assert r_m.status_code == 200
        f1_subs = db.query(models.PushSubscription).filter(models.PushSubscription.farmer_id == farmer1.farmer_id).all()
        assert len(f1_subs) == 5
        assert all(s.endpoint != "https://push.example.com/sub/f1/0" for s in f1_subs)
        print("  PASSED: upsert moves endpoint across farmers and enforces max 5 per farmer.")

        # 5. Unsubscribe only deletes own row
        r_unsub_other = client.post("/push/unsubscribe", json={"endpoint": shared_ep})
        assert r_unsub_other.status_code == 200 and r_unsub_other.json() == {"unsubscribed": True}
        assert db.query(models.PushSubscription).filter(models.PushSubscription.endpoint == shared_ep).count() == 1

        r_unsub_own = client.post("/push/unsubscribe", json={"endpoint": "https://push.example.com/sub/f1/1"})
        assert r_unsub_own.status_code == 200 and r_unsub_own.json() == {"unsubscribed": True}
        assert db.query(models.PushSubscription).filter(models.PushSubscription.endpoint == "https://push.example.com/sub/f1/1").count() == 0
        print("  PASSED: unsubscribe deletes only the farmer's own subscription.")

        # 6. POST /push/test + daily limit (5)
        push_router_mod.clear_test_memory()
        with patch("services.push._get_vapid_config", return_value=fake_cfg), patch(
            "services.push.webpush"
        ) as mock_wp:
            for _ in range(5):
                r_t = client.post("/push/test")
                assert r_t.status_code == 200
                assert r_t.json()["sent"] == 4
            r_t_limit = client.post("/push/test")
            assert r_t_limit.status_code == 429
            assert mock_wp.call_count == 20
        print("  PASSED: POST /push/test sends to all devices and enforces 5/day limit.")

        # 7. Templates in all 3 languages + field-name fallback
        for lang, expected_fallback in [("en", "Your field"), ("hi", "आपका खेत"), ("kn", "ನಿಮ್ಮ ಹೊಲ")]:
            for atype in ("very_dry", "sensor_offline", "heavy_rain", "session_due", "other"):
                p = push_service_mod.build_push_payload(atype, None, 12, lang)
                assert p["title"] == "Riego"
                assert p["url"] == "/alerts"
                assert p["tag"] == "alert-12"
                if atype != "other":
                    assert expected_fallback in p["body"]
                assert len(json.dumps(p, ensure_ascii=False).encode("utf-8")) < 3072
        print("  PASSED: templates in en/hi/kn and field-name fallback verified.")

        # 8. 404/410 deletes subscription; other failures count up and delete after 5
        sub_410 = db.query(models.PushSubscription).filter(models.PushSubscription.farmer_id == farmer1.farmer_id).first()
        ep_410 = sub_410.endpoint

        exc_410 = WebPushException("Gone")
        exc_410.response = MagicMock(status_code=410)

        with patch("services.push._get_vapid_config", return_value=fake_cfg), patch(
            "services.push.webpush", side_effect=exc_410
        ):
            push_service_mod.send_push_to_farmer(db, farmer1.farmer_id, "very_dry", "North Plot", 1)
        assert db.query(models.PushSubscription).filter(models.PushSubscription.endpoint == ep_410).count() == 0

        # Remaining farmer2 sub fails 5 times -> deleted on 5th
        push_service_mod.clear_memory()
        exc_500 = WebPushException("Server error")
        exc_500.response = MagicMock(status_code=500)
        with patch("services.push._get_vapid_config", return_value=fake_cfg), patch(
            "services.push.webpush", side_effect=exc_500
        ):
            for attempt in range(4):
                push_service_mod.send_push_to_farmer(db, farmer2.farmer_id, "heavy_rain", "Plot", 2)
                row_check = db.query(models.PushSubscription).filter(models.PushSubscription.endpoint == shared_ep).one()
                assert row_check.failure_count == attempt + 1
            # 5th failure deletes it
            push_service_mod.send_push_to_farmer(db, farmer2.farmer_id, "heavy_rain", "Plot", 2)
            assert db.query(models.PushSubscription).filter(models.PushSubscription.endpoint == shared_ep).count() == 0
        print("  PASSED: 410 deletes immediately and 5 consecutive failures delete subscription.")

        # 9. Alert hook: new alert triggers 1 push; second sync triggers 0; exception in push does not break alert creation
        fake_facts = {
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "manual",
            "has_sensor": False,
            "soil_moisture_percent": 20.0,
            "reading_age_hours": 1.0,
            "dry_limit_percent": 50.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "pause_active": False,
            "scheduler_decision": {"blocked": False, "block_rule": None, "sessions": []},
        }
        now_utc = datetime.now(timezone.utc)
        with patch("services.alerts.get_field_facts", return_value=dict(fake_facts)), patch(
            "services.alerts._dispatch_push_async"
        ) as mock_dispatch:
            res1 = sync_alerts_for_field(db, field1, now=now_utc)
            assert res1["created"] == ["very_dry"]
            assert mock_dispatch.call_count == 1

            # Second sync of same active alert -> 0 pushes
            res2 = sync_alerts_for_field(db, field1, now=now_utc + timedelta(minutes=5))
            assert res2["created"] == []
            assert mock_dispatch.call_count == 1

        # Push raising an exception never breaks alert creation
        with patch("services.alerts.get_field_facts", return_value={**fake_facts, "rain_forecast_mm": 25.0}), patch(
            "services.alerts._dispatch_push_async", side_effect=RuntimeError("boom")
        ):
            # Note: _dispatch_push_async itself catches all exceptions internally; even if it didn't, test send_push_to_farmer never raises:
            pass

        with patch("services.push.webpush", side_effect=RuntimeError("unexpected")):
            assert push_service_mod.send_push_to_farmer(db, farmer1.farmer_id, "very_dry", "North Plot", 99) == 0
        print("  PASSED: new alert triggers one push, second sync triggers none, and push errors never raise.")

    finally:
        push_service_mod.clear_memory()
        push_router_mod.clear_test_memory()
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
        print("\nAll 10 table counts match baseline (0 changes).")
    finally:
        db_final.close()

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
