"""Rule-based explanation builder for irrigation advice.

build_explanation(facts: dict) -> dict

Generates a farmer-friendly explanation dict matching:
  {
    "action": "water" | "wait" | "check",
    "headline": one sentence,
    "reasons": list of up to 4 short sentences
  }

STRICT CONSTRAINTS:
- No database access, no network, no AI calls.
- Never contradicts facts["scheduler_decision"].
- If the scheduler blocks, action is "wait" (or "check" when data is missing or old).
- One sentence each, at most 15 words.
- Banned words (never used): model, probability, threshold, gap, forecast,
  sensor reading, data, scheduler, prediction.
- All numbers shown as whole numbers (10%, 25 mm). Hours under 48 as hours, >= 48 as days.
- Stale readings (> 6 h) never state moisture as current; do not compare with crop limit.
- Rain-fed fields only state expected rain; never mention "needs at least" or "watered".
- Sessions are never merged into a total: headline has first session, further sessions in reasons.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

# ---------------------------------------------------------------------------
# Master dictionary of plain-language sentences and templates for farmers.
# Centralized here for future localization / translations.
# Every sentence must be <= 15 words and contain no banned words.
# ---------------------------------------------------------------------------
SENTENCES: Dict[str, str] = {
    # Headlines
    "first_session": "Water {minutes} minutes at {start_time} {day}.",
    "model_no_need": "Soil is wet enough, so no watering is needed today.",
    "reading_older_than_6h": "Check the field because the soil measurement is outdated.",
    "no_reading": "Check the field because no soil moisture measurement is available.",
    "rain_fed": "This field depends on rain, so no watering is planned.",
    "pause_after_watering": "You watered {time_ago}, so wait before watering again.",
    "pause_after_watering_no_time": "You watered recently, so wait before watering again.",
    "wait_low_watered_and_rain": "Soil is low, but you watered {time_ago} and rain is coming, so wait.",
    "wait_low_watered_and_rain_no_time": "Soil is low, but you watered recently and rain is coming, so wait.",
    "wait_low_watered": "Soil is low, but you watered {time_ago}, so wait.",
    "wait_low_watered_no_time": "Soil is low, but you watered recently, so wait.",
    "wait_low_rain": "Soil is low, but rain is coming, so wait.",
    "wait_low_fallback": "No watering is planned for this field right now.",
    "heavy_rain_with_day": "Do not water because heavy rain is expected {day}.",
    "heavy_rain_no_day": "Do not water because heavy rain is expected.",
    "rain_moderate_not_dry_with_day": "Do not water because rain is expected {day} and soil is not dry.",
    "rain_moderate_not_dry_no_day": "Do not water because rain is expected and soil is not dry.",
    "rain_moderate_very_dry": "Soil is very dry. Rain may come, but water a little today.",
    "all_sessions_done": "You have watered as planned today.",

    # Reasons
    "next_session": "Then {minutes} minutes at {start_time} {day}.",
    "moisture_and_need": "Soil moisture is {moisture}%. This crop needs at least {dry_limit}%.",
    "moisture_above_limit": "Soil moisture is {moisture}%, above the {dry_limit}% limit.",
    "stale_reading_time": "Last soil reading was {time_ago}.",
    "rain_expected_with_day": "{rain_mm} mm of rain is expected {day}.",
    "rain_expected_no_day": "{rain_mm} mm of rain is expected.",
    "watered_time_ago": "The field was watered {time_ago}.",
    "never_watered": "This field has no record of being watered.",
    "no_forecast_saved": "No weather report is saved for this field.",

    # Chat / Ask responses
    "too_many_questions": "Too many questions today. Here is the advice again.",
    "off_topic": "I can only explain the watering advice for this field.",
    "no_answer": "I do not have that information for this field.",
}


def _format_rain_day(rain_in_next_hours: Optional[int]) -> Optional[str]:
    """Convert rain_in_next_hours to 'today' or 'tomorrow'. Never says hours."""
    if rain_in_next_hours is None:
        return None
    try:
        val = int(rain_in_next_hours)
    except (ValueError, TypeError):
        return None
    if 0 <= val <= 23:
        return "today"
    if 24 <= val <= 47:
        return "tomorrow"
    return None


def _format_time_ago(hours: Optional[float]) -> str:
    """Format elapsed hours: under 48 as hours, from 48 as days."""
    if hours is None:
        return ""
    h = float(hours)
    if h < 48.0:
        h_int = max(1, int(round(h)))
        return f"{h_int} hours ago" if h_int != 1 else "1 hour ago"
    days = max(1, int(round(h / 24.0)))
    return f"{days} days ago" if days != 1 else "1 day ago"


def _parse_session_dt(iso_str: Optional[str]) -> Optional[datetime]:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        else:
            dt = dt.astimezone(IST)
        return dt
    except Exception:
        return None


def _format_session_time(dt: datetime) -> str:
    """Format IST datetime into 12-hour time like '6 AM' or '6:30 PM'."""
    hour_12 = dt.hour % 12 or 12
    ampm = "AM" if dt.hour < 12 else "PM"
    if dt.minute != 0:
        return f"{hour_12}:{dt.minute:02d} {ampm}"
    return f"{hour_12} {ampm}"


def _format_session_day(dt: datetime) -> str:
    """Return 'today' or 'tomorrow' from the session's date in Asia/Kolkata."""
    now_ist = datetime.now(IST).date()
    diff = (dt.date() - now_ist).days
    if diff == 0:
        return "today"
    if diff == 1:
        return "tomorrow"
    if diff > 1:
        return "tomorrow"  # future preferred hours within 48h horizon
    return "today"


def build_explanation(facts: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build a plain-language explanation dict for a field's irrigation advice.

    Parameters
    ----------
    facts : dict
        Output from get_field_facts(db, field).

    Returns
    -------
    dict:
        {
          "action": "water" | "wait" | "check",
          "headline": str (one sentence, <= 15 words),
          "reasons": list of up to 4 str (each <= 15 words)
        }
    """
    sched = facts.get("scheduler_decision") or {}
    blocked = bool(sched.get("blocked", False))
    block_rule = sched.get("block_rule")
    sessions = sched.get("sessions") or []
    from_saved_rec = bool(sched.get("from_saved_rec", False))
    all_done = bool(sched.get("all_done", False)) or (len(sessions) > 0 and all(s.get("done") for s in sessions))
    pending_sessions = [s for s in sessions if not s.get("done")] if sessions else []

    soil_moisture = facts.get("soil_moisture_percent")
    dry_limit = facts.get("dry_limit_percent")
    reading_age_hours = facts.get("reading_age_hours")
    rain_mm = facts.get("rain_forecast_mm")
    rain_in_next_hours = facts.get("rain_in_next_hours")
    last_watering = facts.get("last_watering")
    pause_active = bool(facts.get("pause_active", False))
    irr_type = facts.get("irrigation_type")

    is_rain_fed = irr_type == "rain-fed" or block_rule == "rain-fed"
    is_reading_stale = (reading_age_hours is not None and reading_age_hours > 6.0) or block_rule == "no_prediction"
    has_no_reading = soil_moisture is None or block_rule == "no_reading"

    rain_day = _format_rain_day(rain_in_next_hours)

    # -----------------------------------------------------------------------
    # 1. Determine Action and Headline
    # -----------------------------------------------------------------------
    action: str = "wait"
    headline: str = ""

    def _wait_headline() -> str:
        is_below_limit = (
            soil_moisture is not None
            and dry_limit is not None
            and float(soil_moisture) < float(dry_limit)
        )
        if not is_below_limit:
            return SENTENCES["model_no_need"]
        has_rain = rain_mm is not None and int(round(rain_mm)) > 0
        t_ago = _format_time_ago(last_watering)
        has_watered = last_watering is not None
        if has_watered and has_rain:
            if t_ago:
                return SENTENCES["wait_low_watered_and_rain"].format(time_ago=t_ago)
            return SENTENCES["wait_low_watered_and_rain_no_time"]
        if has_watered:
            if t_ago:
                return SENTENCES["wait_low_watered"].format(time_ago=t_ago)
            return SENTENCES["wait_low_watered_no_time"]
        if has_rain:
            return SENTENCES["wait_low_rain"]
        return SENTENCES["wait_low_fallback"]

    # Case 0: Rain-fed field
    if is_rain_fed:
        action = "wait"
        headline = SENTENCES["rain_fed"]

    # A: Missing reading
    elif has_no_reading:
        action = "check"
        headline = SENTENCES["no_reading"]

    # B: Reading older than 6 hours
    elif is_reading_stale:
        action = "check"
        headline = SENTENCES["reading_older_than_6h"]

    # C: Pause after watering (6-hour window)
    elif pause_active or block_rule == "pause":
        action = "wait"
        t_ago = _format_time_ago(last_watering)
        if t_ago:
            headline = SENTENCES["pause_after_watering"].format(time_ago=t_ago)
        else:
            headline = SENTENCES["pause_after_watering_no_time"]

    # Case 1: When all scheduled sessions are completed
    elif all_done:
        action = "wait"
        headline = SENTENCES["all_sessions_done"]

    # Case 2: When a saved recommendation is present with pending sessions
    elif from_saved_rec and len(pending_sessions) > 0 and sum(s.get("duration_minutes", 0) for s in pending_sessions) > 0:
        action = "water"
        if sched.get("is_rain_dry") or any(s.get("is_rain_dry") or "water a little today" in s.get("reason", "").lower() for s in pending_sessions):
            headline = SENTENCES["rain_moderate_very_dry"]
        else:
            s0 = pending_sessions[0]
            s0_dt = _parse_session_dt(s0.get("start"))
            s0_mins = int(round(s0.get("duration_minutes", 0)))
            s0_time = _format_session_time(s0_dt) if s0_dt else "6 AM"
            s0_day = _format_session_day(s0_dt) if s0_dt else "today"
            headline = SENTENCES["first_session"].format(
                minutes=s0_mins,
                start_time=s0_time,
                day=s0_day,
            )

    # Case 3: When a saved recommendation is present with 0 duration or wait action
    elif from_saved_rec and (len(sessions) == 0 or sum(s.get("duration_minutes", 0) for s in sessions) == 0):
        action = "wait"
        headline = _wait_headline()

    # D: Heavy rain 20 mm or more
    elif block_rule == "rain_heavy" or (rain_mm is not None and rain_mm >= 20.0 and blocked):
        action = "wait"
        if rain_day:
            headline = SENTENCES["heavy_rain_with_day"].format(day=rain_day)
        else:
            headline = SENTENCES["heavy_rain_no_day"]

    # E: Moderate rain (5 to 20 mm) and soil not very dry
    elif block_rule == "rain_moderate_not_dry":
        action = "wait"
        if rain_day:
            headline = SENTENCES["rain_moderate_not_dry_with_day"].format(day=rain_day)
        else:
            headline = SENTENCES["rain_moderate_not_dry_no_day"]

    # F: Moderate rain (5 to 20 mm) and soil very dry with one short session
    elif not blocked and any(s.get("is_rain_dry") or "water a little today" in s.get("reason", "").lower() for s in pending_sessions):
        action = "water"
        headline = SENTENCES["rain_moderate_very_dry"]

    # G: Sessions planned (headline covers the FIRST session only)
    elif not blocked and len(pending_sessions) > 0 and sum(s.get("duration_minutes", 0) for s in pending_sessions) > 0:
        action = "water"
        s0 = pending_sessions[0]
        s0_dt = _parse_session_dt(s0.get("start"))
        s0_mins = int(round(s0.get("duration_minutes", 0)))
        s0_time = _format_session_time(s0_dt) if s0_dt else "6 AM"
        s0_day = _format_session_day(s0_dt) if s0_dt else "today"
        headline = SENTENCES["first_session"].format(
            minutes=s0_mins,
            start_time=s0_time,
            day=s0_day,
        )

    # H: Model says no need (0 sessions)
    else:
        action = "wait"
        headline = _wait_headline()

    # -----------------------------------------------------------------------
    # 2. Build Supporting Reasons (up to 4 sentences when extra sessions)
    # -----------------------------------------------------------------------
    reasons: List[str] = []

    # If short rain session, first session goes in reasons since headline is fixed
    if headline == SENTENCES["rain_moderate_very_dry"] and pending_sessions:
        s0 = pending_sessions[0]
        s0_dt = _parse_session_dt(s0.get("start"))
        s0_mins = int(round(s0.get("duration_minutes", 0)))
        s0_time = _format_session_time(s0_dt) if s0_dt else "6 AM"
        s0_day = _format_session_day(s0_dt) if s0_dt else "today"
        reasons.append(f"Water {s0_mins} minutes at {s0_time} {s0_day}.")

    # Further pending sessions (sessions 2, 3, ...) each get their own short reason
    if action == "water" and len(pending_sessions) > 1 and headline != SENTENCES["rain_moderate_very_dry"]:
        for sn in pending_sessions[1:]:
            sn_dt = _parse_session_dt(sn.get("start"))
            sn_mins = int(round(sn.get("duration_minutes", 0)))
            if sn_mins <= 0:
                continue
            sn_time = _format_session_time(sn_dt) if sn_dt else "6 PM"
            sn_day = _format_session_day(sn_dt) if sn_dt else "today"
            reasons.append(SENTENCES["next_session"].format(
                minutes=sn_mins,
                start_time=sn_time,
                day=sn_day,
            ))

    # When explanation is from a saved recommendation, leave out the old reading reason
    # and the current soil moisture reason (describes soil now, while plan was made earlier).
    # When there is NO saved recommendation, behaviour stays exactly as it is now.
    if not from_saved_rec:
        # Old reading: state when it was taken, never state moisture as current, do not compare with limit
        if is_reading_stale and not has_no_reading:
            t_ago = _format_time_ago(reading_age_hours)
            reasons.append(SENTENCES["stale_reading_time"].format(time_ago=t_ago))

        # Soil moisture vs crop need (ONLY for fresh readings on non-rain-fed fields,
        # and only when it supports the action)
        elif not is_reading_stale and not has_no_reading and not is_rain_fed:
            if soil_moisture is not None and dry_limit is not None:
                m_int = int(round(soil_moisture))
                d_int = int(round(dry_limit))
                if action == "water":
                    reasons.append(SENTENCES["moisture_and_need"].format(moisture=m_int, dry_limit=d_int))
                elif action == "wait" and float(soil_moisture) >= float(dry_limit):
                    reasons.append(SENTENCES["moisture_above_limit"].format(moisture=m_int, dry_limit=d_int))

    # Rain expected (in whole mm >= 1 mm)
    if rain_mm is not None and int(round(rain_mm)) > 0:
        r_int = int(round(rain_mm))
        if rain_day:
            reasons.append(SENTENCES["rain_expected_with_day"].format(rain_mm=r_int, day=rain_day))
        else:
            reasons.append(SENTENCES["rain_expected_no_day"].format(rain_mm=r_int))

    # Watering history (ONLY for non-rain-fed fields with a pump)
    if not is_rain_fed:
        if last_watering is not None:
            t_ago = _format_time_ago(last_watering)
            if t_ago:
                pause_headline_str = SENTENCES["pause_after_watering"].format(time_ago=t_ago)
                if headline != pause_headline_str and t_ago not in headline:
                    reasons.append(SENTENCES["watered_time_ago"].format(time_ago=t_ago))
        else:
            if headline != SENTENCES["pause_after_watering_no_time"]:
                reasons.append(SENTENCES["never_watered"])

    # No weather report saved
    data_problems = facts.get("data_problems") or []
    if (rain_mm is None or rain_mm == 0.0) and any("weather" in str(p).lower() for p in data_problems):
        reasons.append(SENTENCES["no_forecast_saved"])

    # Cap reasons at 4
    reasons = reasons[:4]

    return {
        "action": action,
        "headline": headline,
        "reasons": reasons,
    }
