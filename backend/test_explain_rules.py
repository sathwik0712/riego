"""
Unit test for ml/explain_rules.py.

Covers 12 scenarios:
  1. B1: Fresh reading, very dry soil, 2 sessions planned
  2. B2: Fresh reading, wet soil, model says no need
  3. B3: Fresh reading + irrigation log 2 hours ago (pause active)
  4. B4: Fresh reading, dry soil, 25 mm rain (heavy rain block)
  5. B5: Rain-fed field
  6. Real Field 1: Stale reading (> 6 hours old, 103 h ago)
  7. Real Field 3: Stale reading (270 h ago) + never watered
  8. Real Field 9: No reading available
  9. Moderate rain (5 to 20 mm) and soil not very dry (blocked)
  10. Moderate rain (5 to 20 mm) and soil very dry (one short session)
  11. NEW: 4 sessions over today and tomorrow
  12. NEW: A session that starts tomorrow only

Strict validation checks (fails loudly if any fails):
  - Every sentence has at most 15 words.
  - Zero banned words appear.
  - Every number in every sentence exists in the facts (or valid whole-number conversions).
  - Action follows the scheduler (scheduler blocked -> action cannot be 'water').
  - For action 'water': every session's minutes and start hour appear in the text.
  - For action 'water': no sentence shows a total that mixes sessions.
  - Stale reading: the moisture value must NOT appear in any sentence.
  - Rain-fed field: output must NOT contain 'needs at least' or 'watered'.

NO database access, NO network calls, NO AI calls.
"""

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Set
from zoneinfo import ZoneInfo

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from ml.explain_rules import build_explanation

IST = ZoneInfo("Asia/Kolkata")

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


def _get_allowed_numbers(facts: Dict[str, Any]) -> Set[int]:
    """Collect all valid whole numbers allowed in explanations for this facts dict."""
    allowed: Set[int] = set()

    # Whole percent numbers
    for key in ["soil_moisture_percent", "dry_limit_percent"]:
        val = facts.get(key)
        if val is not None:
            allowed.add(int(round(float(val))))

    # Rain whole mm
    rain_val = facts.get("rain_forecast_mm")
    if rain_val is not None:
        allowed.add(int(round(float(rain_val))))

    # Elapsed times (hours or days)
    for key in ["last_watering", "reading_age_hours"]:
        val = facts.get(key)
        if val is not None:
            h = float(val)
            if h < 48.0:
                allowed.add(max(1, int(round(h))))
            else:
                allowed.add(max(1, int(round(h / 24.0))))

    # Session minutes and start hours (12-hour and 24-hour)
    sched = facts.get("scheduler_decision") or {}
    sessions = sched.get("sessions") or []
    for s in sessions:
        dur = s.get("duration_minutes")
        if dur is not None:
            allowed.add(int(round(float(dur))))
        start_iso = s.get("start")
        if start_iso:
            try:
                dt = datetime.fromisoformat(start_iso)
                allowed.add(dt.hour)
                allowed.add(dt.hour % 12 or 12)
                if dt.minute != 0:
                    allowed.add(dt.minute)
            except Exception:
                pass

    return allowed


def validate_explanation(facts: Dict[str, Any], exp: Dict[str, Any], case_name: str):
    """Enforce every single rule strictly. Fails loudly with AssertionError if violated."""
    action = exp.get("action")
    headline = exp.get("headline", "")
    reasons = exp.get("reasons", [])

    # 1. Action validation
    assert action in ("water", "wait", "check"), (
        f"[{case_name}] Invalid action '{action}'. Must be 'water', 'wait', or 'check'."
    )

    sched = facts.get("scheduler_decision") or {}
    if sched.get("blocked", False):
        assert action != "water", (
            f"[{case_name}] Scheduler is blocked, but action is 'water'!"
        )

    # 2. Maximum reasons
    assert len(reasons) <= 4, f"[{case_name}] Up to 4 reasons allowed, got {len(reasons)}."

    all_texts: List[str] = [headline] + reasons
    full_output_text = " ".join(all_texts)

    # 3. Sentence word count (<= 15 words per sentence)
    for text in all_texts:
        sentences = [s.strip() for s in text.split(".") if s.strip()]
        for s in sentences:
            words = s.split()
            assert len(words) <= 15, (
                f"[{case_name}] Sentence has {len(words)} words (max 15 allowed): '{s}'"
            )

    # 4. Banned words check
    for text in all_texts:
        lower = text.lower()
        for banned in BANNED_WORDS:
            assert banned not in lower, (
                f"[{case_name}] Banned word '{banned}' found in text: '{text}'"
            )

    # 5. Whole numbers check: only allowed numbers in facts may appear
    allowed_numbers = _get_allowed_numbers(facts)
    for text in all_texts:
        found_nums = re.findall(r"\b\d+\b", text)
        for num_str in found_nums:
            num_val = int(num_str)
            assert num_val in allowed_numbers, (
                f"[{case_name}] Disallowed number '{num_val}' found in '{text}'! "
                f"Allowed numbers: {sorted(allowed_numbers)}"
            )

    # 6. Sessions check for action == "water"
    sessions = sched.get("sessions") or []
    if action == "water":
        assert len(sessions) > 0, f"[{case_name}] Action is 'water' but sessions list is empty!"
        for idx, s in enumerate(sessions):
            dur = int(round(s.get("duration_minutes", 0)))
            assert str(dur) in full_output_text, (
                f"[{case_name}] Session {idx+1} minutes ({dur}) not found in text!"
            )
            start_iso = s.get("start")
            if start_iso:
                dt = datetime.fromisoformat(start_iso)
                hour_12 = str(dt.hour % 12 or 12)
                assert hour_12 in full_output_text, (
                    f"[{case_name}] Session {idx+1} start hour ({hour_12}) not found in text!"
                )

        # No sentence may show a total that mixes sessions
        if len(sessions) > 1:
            total_dur = sum(s.get("duration_minutes", 0) for s in sessions)
            for text in all_texts:
                assert str(total_dur) not in text.split(), (
                    f"[{case_name}] Sentence mixes sessions into total '{total_dur}': '{text}'"
                )

    # 7. Stale reading check
    reading_age_hours = facts.get("reading_age_hours")
    is_stale = (reading_age_hours is not None and reading_age_hours > 6.0) or sched.get("block_rule") == "no_prediction"
    if is_stale and facts.get("soil_moisture_percent") is not None:
        moisture_int = int(round(facts["soil_moisture_percent"]))
        # Moisture percentage must not appear in any sentence
        for text in all_texts:
            assert f"{moisture_int}%" not in text, (
                f"[{case_name}] Stale moisture value '{moisture_int}%' found in output: '{text}'"
            )
        assert "needs at least" not in full_output_text.lower(), (
            f"[{case_name}] Stale reading should not be compared with crop's limit!"
        )

    # 8. Rain-fed check
    is_rain_fed = facts.get("irrigation_type") == "rain-fed" or sched.get("block_rule") == "rain-fed"
    if is_rain_fed:
        assert "needs at least" not in full_output_text.lower(), (
            f"[{case_name}] Rain-fed output must not contain 'needs at least'!"
        )
        assert "watered" not in full_output_text.lower(), (
            f"[{case_name}] Rain-fed output must not contain 'watered'!"
        )


def build_handcrafted_facts() -> List[Dict[str, Any]]:
    """Build the 12 facts dicts by hand matching all required test scenarios."""
    now_date = datetime.now(IST).date()
    today_iso = now_date.isoformat()
    tomorrow_iso = (now_date + timedelta(days=1)).isoformat()

    cases = []

    # 1. Case B1 — Fresh reading, very dry soil, 2 sessions planned
    cases.append({
        "name": "B1: Fresh reading, very dry soil (2 sessions planned)",
        "facts": {
            "field_name": "B1 Very Dry Wheat",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 10.0,
            "reading_age_hours": 0.05,
            "dry_limit_percent": 50.0,
            "moisture_gap": -40.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": None,
            "pause_active": False,
            "model_answer": {"irrigate": True, "probability": 0.9812, "duration_minutes": 75},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": False,
                "block_rule": None,
                "sessions": [
                    {"start": f"{today_iso}T06:00:00+05:30", "duration_minutes": 60, "reason": "cool morning"},
                    {"start": f"{today_iso}T18:00:00+05:30", "duration_minutes": 15, "reason": "cool evening"},
                ],
            },
            "data_problems": ["No irrigation log found; field may never have been watered"],
        },
    })

    # 2. Case B2 — Fresh reading, wet soil, model says no need
    cases.append({
        "name": "B2: Fresh reading, wet soil (soil wet enough, 0 sessions)",
        "facts": {
            "field_name": "B2 Wet Wheat",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 75.0,
            "reading_age_hours": 0.05,
            "dry_limit_percent": 50.0,
            "moisture_gap": 25.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": None,
            "pause_active": False,
            "model_answer": {"irrigate": False, "probability": 0.2353, "duration_minutes": 0},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": False,
                "block_rule": None,
                "sessions": [],
            },
            "data_problems": ["No irrigation log found; field may never have been watered"],
        },
    })

    # 3. Case B3 — Fresh reading + irrigation log 2 hours ago (pause active)
    cases.append({
        "name": "B3: Fresh reading + irrigation log 2 h ago (pause active)",
        "facts": {
            "field_name": "B3 Paused Wheat",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 20.0,
            "reading_age_hours": 0.05,
            "dry_limit_percent": 50.0,
            "moisture_gap": -30.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": 2.0,
            "pause_active": True,
            "model_answer": {"irrigate": True, "probability": 0.9696, "duration_minutes": 65},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": True,
                "block_rule": "pause",
                "sessions": [],
            },
            "data_problems": [],
        },
    })

    # 4. Case B4 — Fresh reading, dry soil, 25 mm rain forecast (heavy rain block)
    cases.append({
        "name": "B4: Fresh reading, dry soil, 25 mm rain forecast (heavy rain block)",
        "facts": {
            "field_name": "B4 Heavy Rain Wheat",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 20.0,
            "reading_age_hours": 0.05,
            "dry_limit_percent": 50.0,
            "moisture_gap": -30.0,
            "rain_forecast_mm": 25.0,
            "rain_in_next_hours": 0,
            "last_watering": None,
            "pause_active": False,
            "model_answer": {"irrigate": True, "probability": 0.9806, "duration_minutes": 35},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": True,
                "block_rule": "rain_heavy",
                "sessions": [],
            },
            "data_problems": ["No irrigation log found; field may never have been watered"],
        },
    })

    # 5. Case B5 — Rain-fed field
    cases.append({
        "name": "B5: Rain-fed field (water_source='Rain-fed')",
        "facts": {
            "field_name": "B5 Rain-Fed Rice",
            "crop": "Rice",
            "crop_stage": "Vegetative",
            "irrigation_type": "rain-fed",
            "soil_moisture_percent": 50.0,
            "reading_age_hours": 0.05,
            "dry_limit_percent": 70.0,
            "moisture_gap": -20.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": None,
            "pause_active": False,
            "model_answer": {"irrigate": False, "probability": 0.0003, "duration_minutes": 0},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": True,
                "block_rule": "rain-fed",
                "sessions": [],
            },
            "data_problems": ["No irrigation log found; field may never have been watered"],
        },
    })

    # 6. Real Field 1 — Stale reading (> 6 hours old, 103 h old)
    cases.append({
        "name": "Real Field 1: Stale reading (103 h old)",
        "facts": {
            "field_name": "North field",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 20.0,
            "reading_age_hours": 103.25,
            "dry_limit_percent": 50.0,
            "moisture_gap": -30.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": 102.96,
            "pause_active": False,
            "model_answer": None,
            "model_answer_skip_reason": "Soil moisture reading is 103.2 h old (older than 6 h); model skipped",
            "scheduler_decision": {
                "blocked": True,
                "block_rule": "no_prediction",
                "sessions": [],
            },
            "data_problems": ["Soil moisture reading is 103.2 h old (older than 6 h); model skipped"],
        },
    })

    # 7. Real Field 3 — Stale reading (270 h old) + never watered
    cases.append({
        "name": "Real Field 3: Stale reading (270 h old) + never watered",
        "facts": {
            "field_name": "South field",
            "crop": "Rice",
            "crop_stage": None,
            "irrigation_type": "manual",
            "soil_moisture_percent": 20.0,
            "reading_age_hours": 270.13,
            "dry_limit_percent": 45.0,
            "moisture_gap": -25.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": None,
            "pause_active": False,
            "model_answer": None,
            "model_answer_skip_reason": "Soil moisture reading is 270.1 h old (older than 6 h); model skipped",
            "scheduler_decision": {
                "blocked": True,
                "block_rule": "no_prediction",
                "sessions": [],
            },
            "data_problems": [
                "Field not sown yet; growth stage unknown",
                "No irrigation log found; field may never have been watered",
                "Soil moisture reading is 270.1 h old (older than 6 h); model skipped",
            ],
        },
    })

    # 8. Real Field 9 — No reading available
    cases.append({
        "name": "Real Field 9: No soil moisture reading available",
        "facts": {
            "field_name": "Field 9",
            "crop": "Mustard",
            "crop_stage": "Vegetative",
            "irrigation_type": "manual",
            "soil_moisture_percent": None,
            "reading_age_hours": None,
            "dry_limit_percent": 45.0,
            "moisture_gap": None,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": None,
            "pause_active": False,
            "model_answer": None,
            "model_answer_skip_reason": "No soil moisture reading; model cannot run",
            "scheduler_decision": {
                "blocked": True,
                "block_rule": "no_reading",
                "sessions": [],
            },
            "data_problems": [
                "No sensor installed; soil moisture unavailable",
                "No irrigation log found; field may never have been watered",
            ],
        },
    })

    # 9. Moderate rain (12 mm) and soil not very dry (blocked)
    cases.append({
        "name": "Moderate Rain (12 mm) + Soil not dry (moisture 55%, dry limit 50%)",
        "facts": {
            "field_name": "Moderate Rain Field",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 55.0,
            "reading_age_hours": 0.1,
            "dry_limit_percent": 50.0,
            "moisture_gap": 5.0,
            "rain_forecast_mm": 12.0,
            "rain_in_next_hours": 8,
            "last_watering": 48.0,
            "pause_active": False,
            "model_answer": {"irrigate": True, "probability": 0.85, "duration_minutes": 30},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": True,
                "block_rule": "rain_moderate_not_dry",
                "sessions": [],
            },
            "data_problems": [],
        },
    })

    # 10. Moderate rain (12 mm) and soil very dry (one short session)
    cases.append({
        "name": "Moderate Rain (12 mm) + Soil very dry (short session of 20 min)",
        "facts": {
            "field_name": "Very Dry Rain Field",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 15.0,
            "reading_age_hours": 0.1,
            "dry_limit_percent": 50.0,
            "moisture_gap": -35.0,
            "rain_forecast_mm": 12.0,
            "rain_in_next_hours": 8,
            "last_watering": None,
            "pause_active": False,
            "model_answer": {"irrigate": True, "probability": 0.95, "duration_minutes": 20},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": False,
                "block_rule": None,
                "sessions": [
                    {
                        "start": f"{today_iso}T06:00:00+05:30",
                        "duration_minutes": 20,
                        "is_rain_dry": True,
                        "reason": "Soil is very dry. Rain may come, but water a little today.",
                    }
                ],
            },
            "data_problems": ["No irrigation log found; field may never have been watered"],
        },
    })

    # 11. NEW: 4 sessions over today and tomorrow
    cases.append({
        "name": "Case 11 (NEW): 4 sessions over today and tomorrow",
        "facts": {
            "field_name": "Multi-day Field",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 10.0,
            "reading_age_hours": 0.05,
            "dry_limit_percent": 50.0,
            "moisture_gap": -40.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": None,
            "pause_active": False,
            "model_answer": {"irrigate": True, "probability": 0.99, "duration_minutes": 150},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": False,
                "block_rule": None,
                "sessions": [
                    {"start": f"{today_iso}T06:00:00+05:30", "duration_minutes": 60, "reason": "session 1"},
                    {"start": f"{today_iso}T18:00:00+05:30", "duration_minutes": 15, "reason": "session 2"},
                    {"start": f"{tomorrow_iso}T06:00:00+05:30", "duration_minutes": 60, "reason": "session 3"},
                    {"start": f"{tomorrow_iso}T18:00:00+05:30", "duration_minutes": 15, "reason": "session 4"},
                ],
            },
            "data_problems": ["No irrigation log found; field may never have been watered"],
        },
    })

    # 12. NEW: A session that starts tomorrow only
    cases.append({
        "name": "Case 12 (NEW): A session that starts tomorrow only",
        "facts": {
            "field_name": "Tomorrow Field",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 20.0,
            "reading_age_hours": 0.05,
            "dry_limit_percent": 50.0,
            "moisture_gap": -30.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": None,
            "pause_active": False,
            "model_answer": {"irrigate": True, "probability": 0.90, "duration_minutes": 30},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": False,
                "block_rule": None,
                "sessions": [
                    {"start": f"{tomorrow_iso}T06:00:00+05:30", "duration_minutes": 30, "reason": "morning cool"},
                ],
            },
            "data_problems": ["No irrigation log found; field may never have been watered"],
        },
    })

    # 13. Case 13: All of today's sessions are done
    cases.append({
        "name": "Case 13: All of today's sessions are done (from saved recommendation)",
        "facts": {
            "field_name": "Completed Field",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 20.0,
            "reading_age_hours": 0.05,
            "dry_limit_percent": 50.0,
            "moisture_gap": -30.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": 2.0,
            "pause_active": True,
            "model_answer": {"irrigate": True, "probability": 0.95, "duration_minutes": 60},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": False,
                "block_rule": None,
                "all_done": True,
                "from_saved_rec": True,
                "sessions": [
                    {"start": f"{today_iso}T06:00:00+05:30", "duration_minutes": 60, "done": True, "reason": "morning session"},
                ],
            },
            "data_problems": [],
        },
    })

    # 14. Case 14: Saved pending recommendation with fresh reading (<= 6 hours old)
    cases.append({
        "name": "Case 14: Saved pending recommendation with fresh reading (0.5 h old)",
        "facts": {
            "field_name": "Fresh Reading Saved Rec Field",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 15.0,
            "reading_age_hours": 0.5,
            "dry_limit_percent": 50.0,
            "moisture_gap": -35.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": 48.0,
            "pause_active": False,
            "model_answer": {"irrigate": True, "probability": 0.98, "duration_minutes": 75},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": False,
                "block_rule": None,
                "all_done": False,
                "from_saved_rec": True,
                "sessions": [
                    {"start": f"{today_iso}T06:00:00+05:30", "duration_minutes": 60, "done": False, "reason": "morning session"},
                    {"start": f"{today_iso}T18:00:00+05:30", "duration_minutes": 15, "done": False, "reason": "evening session"},
                ],
            },
            "data_problems": [],
        },
    })

    # 15. Case 15: Saved pending recommendation with stale reading (> 6 hours old) -> check
    cases.append({
        "name": "Case 15: Saved pending recommendation with stale reading (100 h old)",
        "facts": {
            "field_name": "Stale Reading Saved Rec Field",
            "crop": "Wheat",
            "crop_stage": "Vegetative",
            "irrigation_type": "sensor",
            "soil_moisture_percent": 15.0,
            "reading_age_hours": 100.0,
            "dry_limit_percent": 50.0,
            "moisture_gap": -35.0,
            "rain_forecast_mm": 0.0,
            "rain_in_next_hours": None,
            "last_watering": 48.0,
            "pause_active": False,
            "model_answer": {"irrigate": True, "probability": 0.98, "duration_minutes": 75},
            "model_answer_skip_reason": None,
            "scheduler_decision": {
                "blocked": False,
                "block_rule": None,
                "all_done": False,
                "from_saved_rec": True,
                "sessions": [
                    {"start": f"{today_iso}T06:00:00+05:30", "duration_minutes": 60, "done": False, "reason": "morning session"},
                    {"start": f"{today_iso}T18:00:00+05:30", "duration_minutes": 15, "done": False, "reason": "evening session"},
                ],
            },
            "data_problems": [],
        },
    })

    return cases


def main():
    print("=" * 72)
    print("Testing explain_rules.build_explanation across 15 scenarios")
    print("=" * 72)

    cases = build_handcrafted_facts()
    all_passed = True

    for idx, case in enumerate(cases, 1):
        name = case["name"]
        facts = case["facts"]

        explanation = build_explanation(facts)

        print(f"\n--- Case {idx}: {name} ---")
        print(json.dumps(explanation, indent=2, ensure_ascii=False))

        try:
            validate_explanation(facts, explanation, name)
            if idx == 14:
                assert explanation["action"] == "water", "Case 14 must give action 'water'"
                full_text = explanation["headline"] + " " + " ".join(explanation["reasons"])
                assert "reading" not in full_text.lower(), "Case 14 must have no sentence about a reading"
                assert "outdated" not in full_text.lower(), "Case 14 must have no sentence about outdated data"
                assert "last soil" not in full_text.lower(), "Case 14 must not mention last soil reading"
            elif idx == 15:
                assert explanation["action"] == "check", "Case 15 must give action 'check'"
            print(f"✓ Case {idx} validation passed.")
        except AssertionError as err:
            all_passed = False
            print(f"✗ Case {idx} FAILED assertion: {err}")
            raise err

    print("\n" + "=" * 72)
    if all_passed:
        print("ALL 15 EXPLANATION TESTS PASSED SUCCESSFULLY.")
    else:
        print("FAILED: One or more explanation tests failed.")
        sys.exit(1)
    print("=" * 72)


if __name__ == "__main__":
    main()
