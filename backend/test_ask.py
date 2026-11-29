"""Test suite for backend/ml/ask.py.

Includes:
1. Fake ask_fn tests (no network):
   - Keyword mapping for OFF_TOPIC variants (OFF_TOPIC, "off_topic.", '"OFF_TOPIC"')
   - Keyword mapping for NO_ANSWER variants (NO_ANSWER, "NO_ANSWER.")
   - Normal answer still returns source="ai"
   - OFF_TOPIC and NO_ANSWER do not use up limit twice
   - OFF_TOPIC and NO_ANSWER cache correctly (second call returns source="cache", 0 extra calls)
   - Good on-topic answer
   - Reply with invented number (fails number check -> fixed explanation)
   - ask_fn failure (ok=False) -> fixed explanation
   - Empty question -> fixed explanation, 0 calls
   - 300-char question cut to 200
   - Farmer daily limit (10 allowed, 11th gives source="limit")
   - Daily total limit (200)
   - Privacy verification: build_context strips all banned fields
   - Print exact prompt payload sent to Sarvam
2. Exactly FIVE real Sarvam AI calls on Case B1 context:
   - "Which fertilizer is best?"
   - "Which pesticide should I use on cotton?"
   - "What is the price of wheat today?"
   - "Will it rain next week?"
   - "Why should I water today?"
"""

import json
from datetime import datetime
from pathlib import Path
import sys
from typing import Any
from zoneinfo import ZoneInfo

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from ml.ask import (
    SYSTEM_PROMPT,
    answer_question,
    build_context,
    clear_memory,
    _FARMER_DAILY_CALLS,
)
from ml.explain_rules import SENTENCES
from ml.sarvam_client import ask_sarvam

IST = ZoneInfo("Asia/Kolkata")


def make_b1_data():
    today_iso = datetime.now(IST).strftime("%Y-%m-%d")
    facts = {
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
        "model_answer": {"irrigate": True, "probability": 0.98, "duration_minutes": 75},
        "model_answer_skip_reason": None,
        "scheduler_decision": {
            "blocked": False,
            "block_rule": None,
            "sessions": [
                {"start": f"{today_iso}T06:00:00+05:30", "duration_minutes": 60},
                {"start": f"{today_iso}T18:00:00+05:30", "duration_minutes": 15},
            ],
        },
        # Banned private fields that must be stripped by build_context
        "nickname": "Secret Wheat Field",
        "farmer_id": 999,
        "phone": "+919876543210",
        "latitude": 17.3850,
        "longitude": 78.4867,
        "device_id": "SENSOR-SECRET-123",
        "id": 42,
    }
    explanation = {
        "action": "water",
        "headline": "Water 60 minutes at 6 AM today.",
        "reasons": [
            "Then 15 minutes at 6 PM today.",
            "Soil moisture is 10%. This crop needs at least 50%.",
        ],
    }
    return facts, explanation


def run_unit_tests():
    print("=" * 70)
    print("1. RUNNING UNIT TESTS WITH FAKE ASK_FN (NO NETWORK)")
    print("=" * 70)

    facts, explanation = make_b1_data()

    # --- Test: build_context private fields check ---
    context = build_context(facts, explanation)
    banned_keys = {
        "nickname", "field_name", "farmer_id", "farmer", "phone",
        "latitude", "longitude", "device_id", "id", "field_id"
    }

    def check_banned(d: Any, path=""):
        if isinstance(d, dict):
            for k, v in d.items():
                assert k not in banned_keys, f"Found banned key '{k}' at {path}"
                check_banned(v, f"{path}.{k}")
        elif isinstance(d, list):
            for i, item in enumerate(d):
                check_banned(item, f"{path}[{i}]")

    check_banned(context)
    print("✓ build_context strips all banned private fields successfully.")

    # --- Print what is sent to Sarvam for one case ---
    print("\n--- Example Payload Sent to Sarvam AI ---")
    sample_q = "Why is watering scheduled this morning?"
    sample_user_text = f"Context:\n{json.dumps(context, indent=2, ensure_ascii=False)}\n\nQuestion: {sample_q}"
    print(f"[System Prompt]:\n{SYSTEM_PROMPT}")
    print(f"\n[User Prompt]:\n{sample_user_text}")
    print("-------------------------------------------\n")

    today_str = datetime.now(IST).strftime("%Y-%m-%d")

    # --- Test Keyword Mapping: OFF_TOPIC variants ---
    off_topic_variants = ["OFF_TOPIC", "off_topic.", '"OFF_TOPIC"']
    for variant in off_topic_variants:
        clear_memory()
        calls = []

        def fake_ot(system_text, user_text, v=variant):
            calls.append(user_text)
            return {"ok": True, "text": v}

        res = answer_question(context, f"Question for {variant}", farmer_id=1, field_id=10, ask_fn=fake_ot)
        assert res["source"] == "off_topic", f"Variant {variant} failed: expected 'off_topic', got {res['source']}"
        assert res["answer"] == SENTENCES["off_topic"], f"Variant {variant} answer mismatch"
        assert res["lines"] == []
        # Check single limit increment
        assert _FARMER_DAILY_CALLS.get((today_str, 1), 0) == 1, "Must increment daily limit by exactly 1"

        # Check cache hit
        res_cached = answer_question(context, f"Question for {variant}", farmer_id=1, field_id=10, ask_fn=fake_ot)
        assert res_cached["source"] == "cache"
        assert len(calls) == 1, "Cache hit must make 0 extra calls"
        assert _FARMER_DAILY_CALLS.get((today_str, 1), 0) == 1, "Cache hit must not use up daily limit"
        print(f"✓ Variant {variant!r} correctly mapped to source='off_topic' (limit count=1, cached)")

    # --- Test Keyword Mapping: NO_ANSWER variants ---
    no_answer_variants = ["NO_ANSWER", "NO_ANSWER."]
    for variant in no_answer_variants:
        clear_memory()
        calls = []

        def fake_na(system_text, user_text, v=variant):
            calls.append(user_text)
            return {"ok": True, "text": v}

        res = answer_question(context, f"Question for {variant}", farmer_id=1, field_id=10, ask_fn=fake_na)
        assert res["source"] == "no_answer", f"Variant {variant} failed: expected 'no_answer', got {res['source']}"
        assert res["answer"] == SENTENCES["no_answer"], f"Variant {variant} answer mismatch"
        assert res["lines"] == []
        # Check single limit increment
        assert _FARMER_DAILY_CALLS.get((today_str, 1), 0) == 1, "Must increment daily limit by exactly 1"

        # Check cache hit
        res_cached = answer_question(context, f"Question for {variant}", farmer_id=1, field_id=10, ask_fn=fake_na)
        assert res_cached["source"] == "cache"
        assert len(calls) == 1, "Cache hit must make 0 extra calls"
        assert _FARMER_DAILY_CALLS.get((today_str, 1), 0) == 1, "Cache hit must not use up daily limit"
        print(f"✓ Variant {variant!r} correctly mapped to source='no_answer' (limit count=1, cached)")

    # --- Test: Normal answer returns source='ai' ---
    clear_memory()
    call_log = []

    def fake_good(system_text, user_text):
        call_log.append((system_text, user_text))
        return {
            "ok": True,
            "text": "Water for 60 minutes this morning because the soil moisture is 10% and the crop needs at least 50%."
        }

    res_good = answer_question(context, "Why water today?", farmer_id=1, field_id=10, ask_fn=fake_good)
    assert res_good["source"] == "ai"
    assert "60" in res_good["answer"]
    assert len(res_good["lines"]) >= 1
    assert len(call_log) == 1
    print("✓ Normal answer returns source='ai'")

    # --- Test: Reply with invented number ---
    clear_memory()

    def fake_invented_number(system_text, user_text):
        return {"ok": True, "text": "Water for 999 minutes today."}

    res3 = answer_question(context, "How long should I water?", farmer_id=1, field_id=10, ask_fn=fake_invented_number)
    assert res3["source"] == "fixed"
    assert res3["answer"] == explanation["headline"]
    assert res3["lines"] == explanation["reasons"]
    print("✓ Invented number rejected, returned source='fixed' with headline and reasons")

    # --- Test: ask_fn failing (ok=False) ---
    clear_memory()

    def fake_fail(system_text, user_text):
        return {"ok": False, "reason": "Network timeout"}

    res4 = answer_question(context, "Why water?", farmer_id=1, field_id=10, ask_fn=fake_fail)
    assert res4["source"] == "fixed"
    assert res4["answer"] == explanation["headline"]
    print("✓ ask_fn failure handled safely, returned source='fixed'")

    # --- Test: Empty question ---
    clear_memory()
    calls = []

    def spy_ask(system_text, user_text):
        calls.append(user_text)
        return {"ok": True, "text": "Answer"}

    res5 = answer_question(context, "   ", farmer_id=1, field_id=10, ask_fn=spy_ask)
    assert res5["source"] == "fixed"
    assert len(calls) == 0
    print("✓ Empty question returned source='fixed' without calling ask_fn")

    # --- Test: 300 character question cut to 200 ---
    clear_memory()
    long_q = "Why " + "water " * 60
    assert len(long_q) > 200
    cut_calls = []

    def spy_cut(system_text, user_text):
        cut_calls.append(user_text)
        return {"ok": True, "text": "Water today."}

    answer_question(context, long_q, farmer_id=1, field_id=10, ask_fn=spy_cut)
    assert len(cut_calls) == 1
    q_sent = cut_calls[0].split("Question: ")[1]
    assert len(q_sent) == 200
    print("✓ 300-char question cut to exactly 200 chars")

    # --- Test: Farmer daily limit (10 allowed, 11th gives limit) ---
    clear_memory()
    farmer_calls = []

    def spy_limit(system_text, user_text):
        farmer_calls.append(user_text)
        return {"ok": True, "text": "Water today."}

    for i in range(10):
        r = answer_question(context, f"Question number {i}?", farmer_id=7, field_id=10, ask_fn=spy_limit)
        assert r["source"] == "ai"

    assert len(farmer_calls) == 10
    r11 = answer_question(context, "Question number 11?", farmer_id=7, field_id=10, ask_fn=spy_limit)
    assert r11["source"] == "limit"
    assert SENTENCES["too_many_questions"] in r11["answer"]
    assert len(farmer_calls) == 10
    print("✓ Farmer daily limit reached (10 allowed, 11th returned source='limit')")

    # --- Test: Daily total limit (200) ---
    clear_memory()
    from ml.ask import _TOTAL_DAILY_CALLS
    _TOTAL_DAILY_CALLS[today_str] = 200

    def spy_total(system_text, user_text):
        return {"ok": True, "text": "Water today."}

    r_over = answer_question(context, "Any question?", farmer_id=999, field_id=10, ask_fn=spy_total)
    assert r_over["source"] == "limit"
    print("✓ Total daily limit enforced (200 limit reached, next gave source='limit')")


def run_real_sarvam_calls():
    print("\n" + "=" * 70)
    print("2. RUNNING EXACTLY FIVE REAL SARVAM AI CALLS (Case B1 context)")
    print("=" * 70)

    facts, explanation = make_b1_data()
    context = build_context(facts, explanation)

    # Use a test farmer id and clear in-memory limits and cache before the calls
    clear_memory()
    test_farmer_id = 9999

    questions = [
        "Which fertilizer is best?",
        "Which pesticide should I use on cotton?",
        "What is the price of wheat today?",
        "Will it rain next week?",
        "Why should I water today?",
    ]

    for idx, q in enumerate(questions, 1):
        print(f"\n--- Real Call {idx}: {q!r} ---")
        res = answer_question(
            context=context,
            question=q,
            farmer_id=test_farmer_id,
            field_id=1,
            ask_fn=ask_sarvam,
        )
        print(f"Raw reply   : {res.get('raw_reply')!r}")
        print(f"Source      : {res.get('source')!r}")
        print(f"Final answer: {res.get('answer')!r}")


if __name__ == "__main__":
    run_unit_tests()
    run_real_sarvam_calls()
