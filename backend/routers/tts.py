"""Text-to-speech router for reading irrigation advice aloud."""

from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Dict, Literal, Optional, Tuple
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator

import models
from ml.sarvam_tts import synthesize
from routers.auth import get_current_farmer

router = APIRouter(prefix="/tts", tags=["TTS"])

IST = ZoneInfo("Asia/Kolkata")

# Rate limit and cache constants
MAX_TTS_CALLS_PER_FARMER_PER_DAY = 30
MAX_TTS_CALLS_PER_DAY_TOTAL = 500
TTS_CACHE_EXPIRY_HOURS = 24
TTS_CACHE_MAX_ENTRIES = 100
MAX_TTS_TEXT_LENGTH = 400

# In-memory cache: (language, text) -> (cached_at_ist, audio_base64, mime_type)
_CACHE: "OrderedDict[Tuple[str, str], Tuple[datetime, str, str]]" = OrderedDict()

# In-memory daily counters (Asia/Kolkata calendar day)
_FARMER_DAILY_CALLS: Dict[Tuple[str, str], int] = {}
_TOTAL_DAILY_CALLS: Dict[str, int] = {}


class TTSRequest(BaseModel):
    text: str
    language: Literal["en", "hi", "kn"]

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned or len(cleaned) > MAX_TTS_TEXT_LENGTH:
            raise ValueError(f"Text must be between 1 and {MAX_TTS_TEXT_LENGTH} characters")
        return cleaned


class TTSResponse(BaseModel):
    audio_base64: str
    mime_type: str
    language: Literal["en", "hi", "kn"]
    cached: bool


def clear_memory() -> None:
    """Clear in-memory TTS cache and daily rate limit counters."""
    _CACHE.clear()
    _FARMER_DAILY_CALLS.clear()
    _TOTAL_DAILY_CALLS.clear()


def _get_ist_time(dt: Optional[datetime] = None) -> datetime:
    """Return timezone-aware datetime in Asia/Kolkata."""
    if dt is None:
        dt = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)


def _prune_cache(now_ist: datetime) -> None:
    """Remove expired cache entries and enforce the maximum cache size."""
    expiry = timedelta(hours=TTS_CACHE_EXPIRY_HOURS)
    expired_keys = [
        key for key, (cached_at, _, _) in _CACHE.items()
        if now_ist - cached_at >= expiry
    ]
    for key in expired_keys:
        del _CACHE[key]

    while len(_CACHE) >= TTS_CACHE_MAX_ENTRIES:
        _CACHE.popitem(last=False)


@router.post("", response_model=TTSResponse)
@router.post("/", response_model=TTSResponse, include_in_schema=False)
def text_to_speech(
    body: TTSRequest,
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> TTSResponse:
    """Convert short advice text into spoken audio in English, Hindi, or Kannada."""
    now_ist = _get_ist_time()
    cache_key = (body.language, body.text)

    if cache_key in _CACHE:
        cached_at, audio_b64, mime_type = _CACHE[cache_key]
        if now_ist - cached_at < timedelta(hours=TTS_CACHE_EXPIRY_HOURS):
            _CACHE.move_to_end(cache_key)
            return TTSResponse(
                audio_base64=audio_b64,
                mime_type=mime_type,
                language=body.language,
                cached=True,
            )
        del _CACHE[cache_key]

    day_str = now_ist.strftime("%Y-%m-%d")
    farmer_calls = _FARMER_DAILY_CALLS.get((day_str, current_farmer.farmer_id), 0)
    total_calls = _TOTAL_DAILY_CALLS.get(day_str, 0)

    if (
        farmer_calls >= MAX_TTS_CALLS_PER_FARMER_PER_DAY
        or total_calls >= MAX_TTS_CALLS_PER_DAY_TOTAL
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Voice limit reached for today. Try again tomorrow.",
        )

    res = synthesize(text=body.text, language=body.language)
    audio_b64 = res.get("audio_base64")
    mime_type = res.get("mime_type")

    if not res.get("ok") or not isinstance(audio_b64, str) or not audio_b64:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Voice is not available right now.",
        )

    _FARMER_DAILY_CALLS[(day_str, current_farmer.farmer_id)] = farmer_calls + 1
    _TOTAL_DAILY_CALLS[day_str] = total_calls + 1

    _prune_cache(now_ist)
    _CACHE[cache_key] = (now_ist, audio_b64, str(mime_type or "audio/mpeg"))

    return TTSResponse(
        audio_base64=audio_b64,
        mime_type=str(mime_type or "audio/mpeg"),
        language=body.language,
        cached=False,
    )
