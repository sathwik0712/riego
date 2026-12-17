"""
Tests for Batch 3 backend fixes: A-08, A-10, B-01, B-12, B-06.

Uses TestClient, auth override, rolled-back DB transaction, patched external
services (weather, Sarvam, pywebpush, httpx), and a fresh-session table-count
check before and after all calls.
"""

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict
from unittest.mock import patch

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import ml.ask as ask_module  # noqa: E402
import ml.sarvam_translate as sarvam_translate  # noqa: E402
import models  # noqa: E402
import routers.fields as fields_router_module  # noqa: E402
import services.weather  # noqa: E402
from crop_targets import get_target_range  # noqa: E402
from database import SessionLocal, engine, get_db  # noqa: E402
from main import app  # noqa: E402
from routers.auth import get_current_farmer  # noqa: E402
from services.alerts import evaluate_alert_rules  # noqa: E402

TABLES = [
    models.Farmer,
    models.AuthToken,
    models.Field,
    models.SensorReading,
    models.WeatherReading,
    models.ForecastSnapshot,
    models.Recommendation,
    models.IrrigationLog,
    models.Alert,
]


def count_tables(session: Session) -> Dict[str, int]:
    return {model.__tablename__: session.query(model).count() for model in TABLES}


def main() -> None:
    db_check = SessionLocal()
    counts_before = count_tables(db_check)
    farmer_001 = db_check.query(models.Farmer).filter(models.Farmer.farmer_id == "farmer_001").first()
    assert farmer_001 is not None, "farmer_001 not found in DB"
    db_check.close()

    conn = engine.connect()
    trans = conn.begin()
    tx_db = Session(bind=conn)
    tx_farmer = tx_db.query(models.Farmer).filter(models.Farmer.farmer_id == "farmer_001").first()

    app.dependency_overrides[get_db] = lambda: tx_db
    app.dependency_overrides[get_current_farmer] = lambda: tx_farmer

    def _mock_weather(db, field):
        return {
            "current": {
                "temperature_c": 29.0,
                "humidity_percent": 65.0,
                "wind_speed_ms": 2.0,
                "rain_mm_last_hour": 0.0,
            },
            "forecast": [],
        }

    client = TestClient(app)

    try:
        with (
            patch.object(services.weather, "fetch_field_weather", side_effect=_mock_weather),
            patch("pywebpush.webpush", side_effect=RuntimeError("no push")),
            patch("httpx.Client", side_effect=RuntimeError("no httpx")),
        ):
            # ---------------------------------------------------------------
            # 1. B-12: Alert-settings routes registered once each
            # ---------------------------------------------------------------
            get_routes = [
                r for r in fields_router_module.router.routes
                if isinstance(r, APIRoute)
                and r.path == "/fields/{field_id}/alert-settings"
                and "GET" in r.methods
            ]
            put_routes = [
                r for r in fields_router_module.router.routes
                if isinstance(r, APIRoute)
                and r.path == "/fields/{field_id}/alert-settings"
                and "PUT" in r.methods
            ]
            assert len(get_routes) == 1, f"Expected 1 GET alert-settings route, got {len(get_routes)}"
            assert len(put_routes) == 1, f"Expected 1 PUT alert-settings route, got {len(put_routes)}"
            print("PASSED [B-12]: /fields/{field_id}/alert-settings GET and PUT registered once each.")

            # ---------------------------------------------------------------
            # 2. B-01: PUT /farmer/language & GET /auth/me
            # ---------------------------------------------------------------
            app.dependency_overrides.pop(get_current_farmer, None)
            r_unauth = client.put("/farmer/language", json={"language": "hi"})
            assert r_unauth.status_code == 401, f"Expected 401 unauthenticated, got {r_unauth.status_code}"

            app.dependency_overrides[get_current_farmer] = lambda: tx_farmer
            r_bad = client.put("/farmer/language", json={"language": "ta"})
            assert r_bad.status_code == 422, f"Expected 422 invalid language, got {r_bad.status_code}"

            for lang in ("hi", "kn", "en"):
                r_ok = client.put("/farmer/language", json={"language": lang})
                assert r_ok.status_code == 200, f"Expected 200 for {lang}, got {r_ok.status_code}"
                assert r_ok.json()["preferred_language"] == lang
                r_me = client.get("/auth/me")
                assert r_me.status_code == 200
                assert r_me.json()["preferred_language"] == lang
            print("PASSED [B-01]: PUT /farmer/language (en/hi/kn, 422, 401) and GET /auth/me verified.")

            # ---------------------------------------------------------------
            # 3. B-06: /conditions dry_limit & upper_limit
            # ---------------------------------------------------------------
            now_utc = datetime.now(timezone.utc)
            f_cond = models.Field(
                farmer_id=tx_farmer.farmer_id,
                nickname="CondTest",
                latitude=15.4,
                longitude=75.1,
                area=2.0,
                area_unit="acres",
                crop="Wheat",
                sowing_date=date.today() - timedelta(days=30),
                soil_type="Loamy",
                water_source="Borewell",
                irrigation_method="Drip",
                has_sensor=False,
            )
            tx_db.add(f_cond)
            tx_db.flush()

            # No reading -> null limits
            c_noread = client.get(f"/fields/{f_cond.id}/conditions").json()
            assert c_noread["dry_limit"] is None and c_noread["upper_limit"] is None

            # Add reading -> crop_targets limits
            tx_db.add(models.SensorReading(
                time=now_utc - timedelta(minutes=5),
                device_id=f"manual-{f_cond.id}",
                field_id=f_cond.id,
                raw_value=1500,
                moisture_percent=40.0,
                source="manual",
            ))
            tx_db.flush()
            exp_dry, exp_upper = get_target_range("Wheat", "Vegetative")
            c_default = client.get(f"/fields/{f_cond.id}/conditions").json()
            assert c_default["dry_limit"] == float(exp_dry)
            assert c_default["upper_limit"] == float(exp_upper)

            # Custom alert_dry_limit override
            f_cond.alert_dry_limit = 42
            tx_db.flush()
            c_override = client.get(f"/fields/{f_cond.id}/conditions").json()
            assert c_override["dry_limit"] == 42.0
            assert c_override["upper_limit"] == float(exp_upper)

            # Empty crop -> null limits
            f_cond.crop = ""
            tx_db.flush()
            c_nocrop = client.get(f"/fields/{f_cond.id}/conditions").json()
            assert c_nocrop["dry_limit"] is None and c_nocrop["upper_limit"] is None
            print("PASSED [B-06]: /conditions dry_limit and upper_limit verified (default, override, no-reading, no-crop).")

            # ---------------------------------------------------------------
            # 4. A-08: /ask always answers in English & translates once for hi/kn
            # ---------------------------------------------------------------
            assert "Always reply in plain English" in ask_module.SYSTEM_PROMPT
            assert sarvam_translate.SOURCE_LANGUAGE_CODE == "en-IN"

            f_ask = models.Field(
                farmer_id=tx_farmer.farmer_id,
                nickname="AskTest",
                latitude=15.4,
                longitude=75.1,
                area=2.0,
                area_unit="acres",
                crop="Wheat",
                sowing_date=date.today() - timedelta(days=30),
                soil_type="Loamy",
                water_source="Borewell",
                irrigation_method="Drip",
                has_sensor=False,
            )
            tx_db.add(f_ask)
            tx_db.flush()

            translate_calls = []

            def _mock_ask_sarvam(system_text, user_text):
                assert "Always reply in plain English" in system_text
                return {"ok": True, "text": "Water this field today because soil is dry."}

            def _mock_translate(text, target_language, farmer_id="default", **kwargs):
                translate_calls.append((text, target_language, sarvam_translate.SOURCE_LANGUAGE_CODE))
                return {"ok": True, "text": f"[{target_language}] {text}"}

            with (
                patch("routers.fields.ask_sarvam", side_effect=_mock_ask_sarvam),
                patch("routers.fields.translate_text", side_effect=_mock_translate),
            ):
                ask_module.clear_memory()
                translate_calls.clear()
                r_en = client.post(f"/fields/{f_ask.id}/ask", json={"question": "Why water?", "language": "en"}).json()
                assert len(translate_calls) == 0, f"Expected 0 translate calls for en, got {len(translate_calls)}"
                assert r_en["answer_translated"] is None

                ask_module.clear_memory()
                translate_calls.clear()
                r_hi = client.post(f"/fields/{f_ask.id}/ask", json={"question": "पानी क्यों दें?", "language": "hi"}).json()
                assert len(translate_calls) == 1, f"Expected 1 translate call for hi, got {len(translate_calls)}"
                assert translate_calls[0][1] == "hi" and translate_calls[0][2] == "en-IN"
                assert r_hi["answer_translated"].startswith("[hi] ")

                ask_module.clear_memory()
                translate_calls.clear()
                r_kn = client.post(f"/fields/{f_ask.id}/ask", json={"question": "ನೀರು ಏಕೆ?", "language": "kn"}).json()
                assert len(translate_calls) == 1, f"Expected 1 translate call for kn, got {len(translate_calls)}"
                assert translate_calls[0][1] == "kn" and translate_calls[0][2] == "en-IN"
                assert r_kn["answer_translated"].startswith("[kn] ")
            print("PASSED [A-08]: /ask answers in English and translates once for hi/kn, 0 times for en.")

            # ---------------------------------------------------------------
            # 5. A-10: very_dry respects alert_offline_hours and alert_rain_mm
            # ---------------------------------------------------------------
            base_facts = {
                "field_name": "AlertField",
                "crop": "Wheat",
                "crop_stage": "Vegetative",
                "irrigation_type": "sensor",
                "has_sensor": True,
                "soil_moisture_percent": 20.0,
                "dry_limit_percent": 50.0,
                "reading_age_hours": 10.0,
                "rain_forecast_mm": 10.0,
                "rain_in_next_hours": 0,
                "pause_active": False,
                "scheduler_decision": {"blocked": False, "block_rule": None, "sessions": []},
            }
            # Default: 10h > 6h -> very_dry does NOT fire
            types_default = {a["alert_type"] for a in evaluate_alert_rules(base_facts)}
            assert "very_dry" not in types_default

            # Custom alert_offline_hours = 12 (and rain 10 < default 20) -> very_dry FIRES
            facts_custom_off = {**base_facts, "alert_offline_hours": 12}
            types_custom_off = {a["alert_type"] for a in evaluate_alert_rules(facts_custom_off)}
            assert "very_dry" in types_custom_off

            # Custom alert_rain_mm = 10 in <24h window -> heavy_rain fires, very_dry does NOT fire
            facts_custom_rain = {**base_facts, "alert_offline_hours": 12, "alert_rain_mm": 10.0}
            types_custom_rain = {a["alert_type"] for a in evaluate_alert_rules(facts_custom_rain)}
            assert "heavy_rain" in types_custom_rain
            assert "very_dry" not in types_custom_rain

            # Custom alert_rain_mm = 30 (raised above 25 mm) -> heavy_rain does NOT fire, very_dry FIRES even if block_rule='rain_heavy'
            facts_raised_rain = {
                **base_facts,
                "alert_offline_hours": 12,
                "rain_forecast_mm": 25.0,
                "alert_rain_mm": 30.0,
                "scheduler_decision": {"blocked": True, "block_rule": "rain_heavy", "sessions": []},
            }
            types_raised_rain = {a["alert_type"] for a in evaluate_alert_rules(facts_raised_rain)}
            assert "heavy_rain" not in types_raised_rain
            assert "very_dry" in types_raised_rain

            # Rain only in 24-48h window never suppresses very_dry (even with custom alert_rain_mm)
            facts_24_48 = {
                **base_facts,
                "alert_offline_hours": 12,
                "rain_forecast_mm": 25.0,
                "rain_in_next_hours": 24,
                "alert_rain_mm": 10.0,
            }
            types_24_48 = {a["alert_type"] for a in evaluate_alert_rules(facts_24_48)}
            assert "heavy_rain" in types_24_48
            assert "very_dry" in types_24_48
            print("PASSED [A-10]: very_dry respects custom alert_offline_hours, custom alert_rain_mm (lower/raise), and 24-48h timing.")

    finally:
        trans.rollback()
        conn.close()
        app.dependency_overrides.clear()

    db_after = SessionLocal()
    counts_after = count_tables(db_after)
    db_after.close()

    diffs = {t: counts_after[t] - counts_before[t] for t in counts_before if counts_after[t] != counts_before[t]}
    if diffs:
        print(f"FAILED: Table counts changed: {diffs}")
        sys.exit(1)
    print("OK: All table counts unchanged (diff = 0 across all tables).")
    print("ALL BATCH 3 TESTS PASSED.")


if __name__ == "__main__":
    main()
