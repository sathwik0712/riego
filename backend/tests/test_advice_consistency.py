"""
Consistency tests for irrigation advice, explanations, and recommendations (A-01..A-06).

Uses TestClient, auth override, rolled-back DB transaction, patched external
services (weather, Sarvam, pywebpush, httpx), and a fresh-session table-count
check before and after all calls.
"""

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models  # noqa: E402
import services.weather  # noqa: E402
from database import SessionLocal, engine, get_db  # noqa: E402
from main import app  # noqa: E402
from ml.explain_rules import build_explanation  # noqa: E402
from routers.auth import get_current_farmer  # noqa: E402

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


def assert_common_rules(
    case_name: str,
    action: str,
    headline: str,
    reasons: List[str],
    moisture: Any = None,
    dry_limit: Any = None,
) -> None:
    assert action in ("water", "wait", "check"), f"[{case_name}] invalid action: {action}"
    assert isinstance(headline, str) and headline.strip(), f"[{case_name}] empty headline"
    all_text = " ".join([headline] + list(reasons or [])).lower()

    # Never empty time phrase
    assert "watered ," not in all_text, f"[{case_name}] empty time phrase in: {all_text}"
    assert "was ," not in all_text, f"[{case_name}] empty time phrase in: {all_text}"
    assert "  " not in headline, f"[{case_name}] double space in headline: {headline!r}"

    # Never claim adequate / wet enough when moisture < dry_limit (or moisture unknown)
    if moisture is None or (dry_limit is not None and float(moisture) < float(dry_limit)):
        assert "adequate" not in all_text, f"[{case_name}] 'adequate' used when dry/unknown: {all_text}"
        assert "wet enough" not in all_text, f"[{case_name}] 'wet enough' used when dry/unknown: {all_text}"

    # Action matches text
    if action == "wait":
        assert not headline.lower().startswith("water "), f"[{case_name}] action='wait' but headline starts with Water: {headline}"
    elif action == "check":
        assert not headline.lower().startswith("water "), f"[{case_name}] action='check' but headline starts with Water: {headline}"
    elif action == "water":
        assert "skip irrigation" not in headline.lower(), f"[{case_name}] action='water' but headline says skip: {headline}"


def _make_field(
    tx_db: Session,
    farmer_id: str,
    nickname: str = "Test Wheat",
    crop: str = "Wheat",
    sowing_date: date | None = None,
    has_sensor: bool = True,
    device_id: str | None = None,
) -> models.Field:
    if sowing_date is None:
        sowing_date = date.today() - timedelta(days=30)
    field = models.Field(
        farmer_id=farmer_id,
        nickname=nickname,
        latitude=15.4,
        longitude=75.1,
        area=2.0,
        area_unit="acres",
        crop=crop,
        sowing_date=sowing_date,
        soil_type="Loamy",
        water_source="Borewell",
        irrigation_method="Drip",
        has_sensor=has_sensor,
        device_id=device_id,
    )
    tx_db.add(field)
    tx_db.flush()
    return field


def _add_reading(tx_db: Session, field: models.Field, moisture: float, hours_ago: float) -> None:
    now_utc = datetime.now(timezone.utc)
    ts = now_utc - timedelta(hours=hours_ago)
    dev_id = field.device_id or f"manual-{field.id}"
    tx_db.add(
        models.SensorReading(
            time=ts,
            device_id=dev_id,
            field_id=field.id,
            raw_value=int(round(moisture * 30)),
            moisture_percent=moisture,
            source="sensor" if field.has_sensor else "manual",
        )
    )
    tx_db.flush()


def _add_forecast(tx_db: Session, field_id: int, rain_day0: float, rain_day1: float = 0.0) -> None:
    now_utc = datetime.now(timezone.utc)
    today = now_utc.date()
    d0 = today.isoformat()
    d1 = (today + timedelta(days=1)).isoformat()
    tx_db.add(
        models.ForecastSnapshot(
            field_id=field_id,
            fetched_at=now_utc,
            rain_next_24h_mm=rain_day0,
            rain_chance_next_24h=80.0 if (rain_day0 + rain_day1) > 0 else 0.0,
            max_temp_next_24h=30.0,
            daily_summary=[
                {"date": d0, "total_rain_mm": rain_day0, "rain_expected": rain_day0 > 0},
                {"date": d1, "total_rain_mm": rain_day1, "rain_expected": rain_day1 > 0},
            ],
        )
    )
    tx_db.flush()


def main() -> None:
    db_check = SessionLocal()
    counts_before = count_tables(db_check)
    farmer_001 = db_check.query(models.Farmer).filter(models.Farmer.farmer_id == "farmer_001").first()
    assert farmer_001 is not None, "farmer_001 not found in DB"
    db_check.close()

    conn = engine.connect()
    trans = conn.begin()
    tx_db = Session(bind=conn)

    app.dependency_overrides[get_db] = lambda: tx_db
    app.dependency_overrides[get_current_farmer] = lambda: farmer_001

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
            patch("ml.sarvam_client.ask_sarvam", side_effect=RuntimeError("no sarvam")),
            patch("ml.sarvam_translate.translate_text", side_effect=RuntimeError("no translate")),
            patch("pywebpush.webpush", side_effect=RuntimeError("no push")),
            patch("httpx.Client", side_effect=RuntimeError("no httpx")),
        ):
            # Case 1: Dry field watered 15h ago + 2 mm rain (unit + endpoint)
            f1_facts = {
                "field_name": "Wheat 1",
                "crop": "Wheat",
                "crop_stage": "Vegetative",
                "irrigation_type": "sensor",
                "soil_moisture_percent": 20.0,
                "reading_age_hours": 0.5,
                "dry_limit_percent": 50.0,
                "moisture_gap": -30.0,
                "rain_forecast_mm": 2.0,
                "rain_in_next_hours": 0,
                "last_watering": 15.0,
                "pause_active": False,
                "scheduler_decision": {"blocked": False, "block_rule": None, "sessions": []},
                "data_problems": [],
            }
            exp1 = build_explanation(f1_facts)
            assert_common_rules("case1_dry_15h_2mm", exp1["action"], exp1["headline"], exp1["reasons"], 20.0, 50.0)
            assert exp1["action"] == "wait"
            assert "15 hours ago" in exp1["headline"]
            assert "This crop needs at least" not in " ".join(exp1["reasons"])
            print(f"[1] dry + 15h + 2mm: action={exp1['action']} | {exp1['headline']} | {exp1['reasons']}")

            # Case 2: Dry field + rain only (unit)
            f2_facts = {
                **f1_facts,
                "last_watering": None,
                "rain_forecast_mm": 3.0,
            }
            exp2 = build_explanation(f2_facts)
            assert_common_rules("case2_dry_rain_only", exp2["action"], exp2["headline"], exp2["reasons"], 20.0, 50.0)
            assert exp2["action"] == "wait"
            assert "rain is coming" in exp2["headline"].lower()
            assert "This crop needs at least" not in " ".join(exp2["reasons"])
            print(f"[2] dry + rain only: action={exp2['action']} | {exp2['headline']} | {exp2['reasons']}")

            # Case 3: Dry field + recent watering only (unit)
            f3_facts = {
                **f1_facts,
                "rain_forecast_mm": 0.0,
                "rain_in_next_hours": None,
                "last_watering": 10.0,
            }
            exp3 = build_explanation(f3_facts)
            assert_common_rules("case3_dry_watered_only", exp3["action"], exp3["headline"], exp3["reasons"], 20.0, 50.0)
            assert exp3["action"] == "wait"
            assert "10 hours ago" in exp3["headline"]
            assert "This crop needs at least" not in " ".join(exp3["reasons"])
            print(f"[3] dry + watered only: action={exp3['action']} | {exp3['headline']} | {exp3['reasons']}")

            # Case 4: No reading (endpoint: /recommendation & /explain)
            f4 = _make_field(tx_db, farmer_001.farmer_id, nickname="NoRead", has_sensor=False)
            r4_rec = client.get(f"/fields/{f4.id}/recommendation").json()
            r4_exp = client.get(f"/fields/{f4.id}/explain").json()
            assert_common_rules("case4_no_reading_rec", r4_rec["action"], r4_rec["advice_text"], [], None, 50.0)
            assert_common_rules("case4_no_reading_exp", r4_exp["action"], r4_exp["headline"], r4_exp["reasons"], None, 50.0)
            assert r4_rec["action"] == "check"
            assert r4_exp["action"] == "check"
            print(f"[4] no reading: rec=({r4_rec['action']}) {r4_rec['advice_text']} | exp=({r4_exp['action']}) {r4_exp['headline']}")

            # Case 5: Not sown (endpoint: /recommendation & /explain)
            f5 = _make_field(
                tx_db,
                farmer_001.farmer_id,
                nickname="NotSown",
                sowing_date=date.today() + timedelta(days=5),
                has_sensor=False,
            )
            r5_rec = client.get(f"/fields/{f5.id}/recommendation").json()
            r5_exp = client.get(f"/fields/{f5.id}/explain").json()
            assert_common_rules("case5_not_sown_rec", r5_rec["action"], r5_rec["advice_text"], [], None, 50.0)
            assert_common_rules("case5_not_sown_exp", r5_exp["action"], r5_exp["headline"], r5_exp["reasons"], None, 50.0)
            assert r5_rec["action"] == "check"
            assert "not sown" in r5_rec["advice_text"].lower()
            print(f"[5] not sown: rec=({r5_rec['action']}) {r5_rec['advice_text']} | exp=({r5_exp['action']}) {r5_exp['headline']}")

            # Case 6: Stale reading (even if a saved pending rec exists — A-04!)
            f6 = _make_field(tx_db, farmer_001.farmer_id, nickname="StaleField", device_id="dev-stale-test-999")
            _add_reading(tx_db, f6, moisture=20.0, hours_ago=10.0)
            r6_rec = client.get(f"/fields/{f6.id}/recommendation").json()
            assert_common_rules("case6_stale_rec", r6_rec["action"], r6_rec["advice_text"], [], 20.0, 50.0)
            assert r6_rec["action"] == "check"
            # Also add a pending rec to verify A-04 (stale beats saved rec in /explain)
            tx_db.add(
                models.Recommendation(
                    field_id=f6.id,
                    advice_text="Water StaleField at 6 AM for 30 minutes.",
                    action="water",
                    water_at=datetime.now(timezone.utc) + timedelta(hours=2),
                    duration_minutes=30,
                    source="ml",
                    status="pending",
                )
            )
            tx_db.flush()
            r6_exp = client.get(f"/fields/{f6.id}/explain").json()
            assert_common_rules("case6_stale_exp", r6_exp["action"], r6_exp["headline"], r6_exp["reasons"], 20.0, 50.0)
            assert r6_exp["action"] == "check"
            print(f"[6] stale reading: rec=({r6_rec['action']}) {r6_rec['advice_text']} | exp=({r6_exp['action']}) {r6_exp['headline']}")

            # Case 7: Heavy rain skips all slots (A-03)
            f7 = _make_field(tx_db, farmer_001.farmer_id, nickname="RainField", device_id="dev-rain-test-999")
            _add_reading(tx_db, f7, moisture=20.0, hours_ago=0.5)
            _add_forecast(tx_db, f7.id, rain_day0=25.0, rain_day1=25.0)
            with patch("routers.recommendations.predict_for_field", return_value={
                "status": "ok",
                "field_id": f7.id,
                "should_irrigate": True,
                "duration_minutes": 40,
                "latest_moisture_pct": 20.0,
                "raw_row": {"crop": "Wheat", "growth_stage": "Vegetative"},
            }), patch("routers.recommendations.ensure_recommendation", return_value={"result": "not_needed"}):
                r7_rec = client.get(f"/fields/{f7.id}/recommendation").json()
            assert_common_rules("case7_heavy_rain_rec", r7_rec["action"], r7_rec["advice_text"], [], 20.0, 50.0)
            assert r7_rec["action"] == "wait"
            assert "heavy rain" in r7_rec["advice_text"].lower()
            print(f"[7] heavy rain skips slots: rec=({r7_rec['action']}) {r7_rec['advice_text']}")

            # Case 8: Pause active with irrigated_at None (A-06)
            f8 = _make_field(tx_db, farmer_001.farmer_id, nickname="PauseNone", device_id="dev-pause-test-999")
            _add_reading(tx_db, f8, moisture=25.0, hours_ago=0.5)
            now_utc = datetime.now(timezone.utc)
            tx_db.add(
                models.IrrigationLog(
                    field_id=f8.id,
                    started_at=now_utc - timedelta(hours=1),
                    irrigated_at=None,
                    duration_minutes=30,
                    source="farmer",
                    event_source="farmer_tap",
                )
            )
            tx_db.flush()
            r8_exp = client.get(f"/fields/{f8.id}/explain").json()
            assert_common_rules("case8_pause_none", r8_exp["action"], r8_exp["headline"], r8_exp["reasons"], 25.0, 50.0)
            assert r8_exp["action"] == "wait"
            print(f"[8] pause irrigated_at=None: exp=({r8_exp['action']}) {r8_exp['headline']}")

            # Case 9: Saved rain-dry recommendation (A-05)
            f9 = _make_field(tx_db, farmer_001.farmer_id, nickname="RainDrySaved", device_id="dev-raindry-test-999")
            _add_reading(tx_db, f9, moisture=20.0, hours_ago=0.5)
            _add_forecast(tx_db, f9.id, rain_day0=10.0, rain_day1=0.0)
            tx_db.add(
                models.Recommendation(
                    field_id=f9.id,
                    advice_text="Soil is very dry. Rain may come, but water a little today.",
                    action="water",
                    water_at=now_utc + timedelta(hours=2),
                    duration_minutes=20,
                    source="ml",
                    status="pending",
                )
            )
            tx_db.flush()
            r9_exp = client.get(f"/fields/{f9.id}/explain").json()
            assert_common_rules("case9_saved_rain_dry", r9_exp["action"], r9_exp["headline"], r9_exp["reasons"], 20.0, 50.0)
            assert r9_exp["action"] == "water"
            assert r9_exp["headline"] == "Soil is very dry. Rain may come, but water a little today."
            print(f"[9] saved rain-dry: exp=({r9_exp['action']}) {r9_exp['headline']} | {r9_exp['reasons']}")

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
    print("ALL 9 ADVICE CONSISTENCY CASES PASSED.")


if __name__ == "__main__":
    main()
