"""Small Sarvam AI client for English-to-Hindi/Kannada text translation.

Read-only HTTP client. Never writes to database.
Never prints, logs, or returns the API key or raw error bodies.
"""

import os
import re
from collections import Counter, OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

SARVAM_TRANSLATE_URL = "https://api.sarvam.ai/translate"  # Sarvam REST text translation endpoint
SARVAM_TRANSLATE_MODEL = "sarvam-translate:v1"  # Supports up to 2000 chars and en-IN to hi-IN/kn-IN
SOURCE_LANGUAGE_CODE = "en-IN"  # Source language code for English advice text
NUMERALS_FORMAT = "international"  # Keep Latin digits (0-9) in translated output
TIMEOUT_SECONDS = 15  # HTTP request timeout in seconds
MAX_CHUNK_CHARS = 1800  # Split text longer than 1800 characters at sentence ends

IST = ZoneInfo("Asia/Kolkata")

TRANSLATE_CACHE_MAX_ENTRIES = 200
TRANSLATE_CACHE_EXPIRY_HOURS = 24
MAX_TRANSLATE_CALLS_PER_FARMER_PER_DAY = 60
MAX_TRANSLATE_CALLS_PER_DAY_TOTAL = 1000

LANGUAGE_MAP: Dict[str, str] = {
    "hi": "hi-IN",
    "kn": "kn-IN",
}

# In-memory cache: (language, text) -> (cached_at_ist, translated_text)
_CACHE: "OrderedDict[Tuple[str, str], Tuple[datetime, str]]" = OrderedDict()

# In-memory daily counters (Asia/Kolkata calendar day)
_FARMER_DAILY_CALLS: Dict[Tuple[str, str], int] = {}
_TOTAL_DAILY_CALLS: Dict[str, int] = {}


def clear_memory() -> None:
    """Clear in-memory translation cache and daily rate limit counters."""
    _CACHE.clear()
    _FARMER_DAILY_CALLS.clear()
    _TOTAL_DAILY_CALLS.clear()


def _get_api_key() -> Optional[str]:
    """Retrieve SARVAM_API key from environment without exposing it."""
    load_dotenv(dotenv_path=ENV_PATH)
    key = os.getenv("SARVAM_API")
    if key and key.strip():
        return key.strip()
    return None


def _get_ist_time(dt: Optional[datetime] = None) -> datetime:
    """Return timezone-aware datetime in Asia/Kolkata."""
    if dt is None:
        dt = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)


def _prune_cache(now_ist: datetime) -> None:
    """Remove expired cache entries and enforce the maximum cache size."""
    expiry = timedelta(hours=TRANSLATE_CACHE_EXPIRY_HOURS)
    expired_keys = [
        key for key, (cached_at, _) in _CACHE.items()
        if now_ist - cached_at >= expiry
    ]
    for key in expired_keys:
        del _CACHE[key]

    while len(_CACHE) >= TRANSLATE_CACHE_MAX_ENTRIES:
        _CACHE.popitem(last=False)


def _split_into_chunks(text: str, max_chars: int = MAX_CHUNK_CHARS) -> List[str]:
    """Split text at sentence boundaries into chunks of at most max_chars."""
    if len(text) <= max_chars:
        return [text]

    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: List[str] = []
    current = ""

    for sentence in sentences:
        if not sentence:
            continue
        if len(sentence) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(sentence), max_chars):
                chunks.append(sentence[i : i + max_chars])
            continue

        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = sentence

    if current:
        chunks.append(current)

    return chunks or [text[:max_chars]]


def _numbers_preserved(source_text: str, translated_text: str) -> bool:
    """Verify every number token in source_text also appears in translated_text."""
    source_nums = Counter(re.findall(r"\d+(?:\.\d+)?", source_text))
    if not source_nums:
        return True
    target_nums = Counter(re.findall(r"\d+(?:\.\d+)?", translated_text))
    return all(target_nums[num] >= count for num, count in source_nums.items())


def translate_text(
    text: str,
    language: str,
    api_key: Optional[str] = None,
    farmer_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Translate English advice text into Hindi or Kannada using Sarvam Translate.

    Returns:
        {"ok": True, "text": str}
        or
        {"ok": False, "reason": str}

    Never raises. Never includes the API key or raw error bodies.
    """
    try:
        if not isinstance(text, str):
            return {"ok": False, "reason": "invalid_text"}

        if language == "en":
            return {"ok": True, "text": text}

        target_code = LANGUAGE_MAP.get(language)
        if not target_code:
            return {"ok": False, "reason": "invalid_language"}

        cleaned_text = text.strip()
        if not cleaned_text:
            return {"ok": True, "text": text}

        now_ist = _get_ist_time()
        cache_key = (language, cleaned_text)

        if cache_key in _CACHE:
            cached_at, cached_translation = _CACHE[cache_key]
            if now_ist - cached_at < timedelta(hours=TRANSLATE_CACHE_EXPIRY_HOURS):
                _CACHE.move_to_end(cache_key)
                return {"ok": True, "text": cached_translation}
            del _CACHE[cache_key]

        key = api_key if api_key is not None else _get_api_key()
        if not key or not key.strip():
            return {"ok": False, "reason": "missing_key"}
        key = key.strip()

        day_str = now_ist.strftime("%Y-%m-%d")
        chunks = _split_into_chunks(cleaned_text, MAX_CHUNK_CHARS)
        translated_chunks: List[str] = []

        headers = {
            "api-subscription-key": key,
            "Content-Type": "application/json",
        }

        with httpx.Client(timeout=float(TIMEOUT_SECONDS)) as client:
            for chunk in chunks:
                farmer_calls = (
                    _FARMER_DAILY_CALLS.get((day_str, farmer_id), 0)
                    if farmer_id
                    else 0
                )
                total_calls = _TOTAL_DAILY_CALLS.get(day_str, 0)

                if (
                    (farmer_id and farmer_calls >= MAX_TRANSLATE_CALLS_PER_FARMER_PER_DAY)
                    or total_calls >= MAX_TRANSLATE_CALLS_PER_DAY_TOTAL
                ):
                    return {"ok": False, "reason": "limit"}

                payload = {
                    "input": chunk,
                    "source_language_code": SOURCE_LANGUAGE_CODE,
                    "target_language_code": target_code,
                    "model": SARVAM_TRANSLATE_MODEL,
                    "numerals_format": NUMERALS_FORMAT,
                }
                response = client.post(SARVAM_TRANSLATE_URL, headers=headers, json=payload)

                if response.status_code != 200:
                    return {"ok": False, "reason": "unavailable"}

                data = response.json()
                translated_piece = (
                    data.get("translated_text") if isinstance(data, dict) else None
                )
                if not isinstance(translated_piece, str) or not translated_piece.strip():
                    return {"ok": False, "reason": "empty_translation"}

                if farmer_id:
                    _FARMER_DAILY_CALLS[(day_str, farmer_id)] = farmer_calls + 1
                _TOTAL_DAILY_CALLS[day_str] = total_calls + 1
                translated_chunks.append(translated_piece.strip())

        full_translation = " ".join(translated_chunks).strip()
        if not _numbers_preserved(cleaned_text, full_translation):
            return {"ok": False, "reason": "number_mismatch"}

        _prune_cache(now_ist)
        _CACHE[cache_key] = (now_ist, full_translation)
        return {"ok": True, "text": full_translation}
    except httpx.TimeoutException:
        return {"ok": False, "reason": "timeout"}
    except Exception:
        return {"ok": False, "reason": "unavailable"}
