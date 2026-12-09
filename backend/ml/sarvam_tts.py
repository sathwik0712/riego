"""Small Sarvam AI client for text-to-speech synthesis.

Read-only HTTP client. Never writes to database.
Never prints, logs, or returns the API key or raw error bodies.
"""

import os
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"  # Sarvam REST text-to-speech endpoint
SARVAM_TTS_MODEL = "bulbul:v3"  # Bulbul v3 supports en-IN, hi-IN, and kn-IN with named speakers
SARVAM_TTS_SPEAKER = "priya"  # Classic Bulbul v3 voice supporting en-IN, hi-IN, and kn-IN
SARVAM_TTS_CODEC = "mp3"  # Compact MP3 audio codec supported by the convert endpoint
SARVAM_TTS_SAMPLE_RATE = 16000  # Modest 16 kHz sample rate to keep audio replies small
SARVAM_TTS_MIME_TYPE = "audio/mpeg"  # MIME type matching the MP3 output codec
TIMEOUT_SECONDS = 15  # HTTP request timeout in seconds

LANGUAGE_MAP: Dict[str, str] = {
    "en": "en-IN",
    "hi": "hi-IN",
    "kn": "kn-IN",
}


def _get_api_key() -> Optional[str]:
    """Retrieve SARVAM_API key from environment without exposing it."""
    load_dotenv(dotenv_path=ENV_PATH)
    key = os.getenv("SARVAM_API")
    if key and key.strip():
        return key.strip()
    return None


def synthesize(
    text: str,
    language: str,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Synthesize speech audio for the given text and app language code.

    Returns:
        {"ok": True, "audio_base64": str, "mime_type": str}
        or
        {"ok": False, "reason": str}

    Never raises. Never includes the API key or raw error bodies.
    """
    try:
        language_code = LANGUAGE_MAP.get(language)
        if not language_code:
            return {"ok": False, "reason": "invalid_language"}

        cleaned_text = text.strip() if isinstance(text, str) else ""
        if not cleaned_text:
            return {"ok": False, "reason": "empty_text"}

        key = api_key if api_key is not None else _get_api_key()
        if not key or not key.strip():
            return {"ok": False, "reason": "missing_key"}
        key = key.strip()

        headers = {
            "api-subscription-key": key,
            "Content-Type": "application/json",
        }
        payload = {
            "text": cleaned_text,
            "language_code": language_code,
            "model": SARVAM_TTS_MODEL,
            "speaker": SARVAM_TTS_SPEAKER,
            "output_audio_codec": SARVAM_TTS_CODEC,
            "speech_sample_rate": SARVAM_TTS_SAMPLE_RATE,
        }

        with httpx.Client(timeout=float(TIMEOUT_SECONDS)) as client:
            response = client.post(SARVAM_TTS_URL, headers=headers, json=payload)

        if response.status_code != 200:
            return {"ok": False, "reason": "unavailable"}

        data = response.json()
        audios = data.get("audios") if isinstance(data, dict) else None
        if not isinstance(audios, list) or not audios:
            return {"ok": False, "reason": "no_audio"}

        first_audio = audios[0]
        if not isinstance(first_audio, str) or not first_audio.strip():
            return {"ok": False, "reason": "no_audio"}

        return {
            "ok": True,
            "audio_base64": first_audio.strip(),
            "mime_type": SARVAM_TTS_MIME_TYPE,
        }
    except httpx.TimeoutException:
        return {"ok": False, "reason": "timeout"}
    except Exception:
        return {"ok": False, "reason": "unavailable"}
