"""Small Sarvam AI client for chat completions.

Read-only HTTP client. Never writes to database.
Never prints, logs, or returns the API key.
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, Optional
import httpx
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

SARVAM_URL = "https://api.sarvam.ai/v1/chat/completions"
SARVAM_MODEL = "sarvam-105b-conversations"
TIMEOUT_SECONDS = 15
MAX_REPLY_TOKENS = 200


def _get_api_key() -> Optional[str]:
    """Retrieve SARVAM_API key from environment without exposing it."""
    load_dotenv(dotenv_path=ENV_PATH)
    key = os.getenv("SARVAM_API")
    if key and key.strip():
        return key.strip()
    return None


def _strip_thinking(text: str) -> str:
    """Strip reasoning/thinking content inside <think>...</think> or <thought>...</thought> tags."""
    if not text:
        return ""
    # Strip paired tags
    cleaned = re.sub(r"<(think|thought)>.*?</\1>", "", text, flags=re.DOTALL | re.IGNORECASE)
    # Strip dangling/unclosed tag if output was truncated
    cleaned = re.sub(r"<(think|thought)>.*", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    return cleaned.strip()


def ask_sarvam(
    system_text: str,
    user_text: str,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Send a chat completion to Sarvam AI with system and user messages.

    Returns:
        {"ok": True, "text": reply, "tokens": usage, "status_code": int, "raw_keys": list}
        or
        {"ok": False, "reason": short plain reason, "status_code": Optional[int]}

    Never raises. Never writes to database. Strips thinking tags if present.
    """
    try:
        key = api_key if api_key is not None else _get_api_key()
        if not key or not key.strip():
            return {
                "ok": False,
                "reason": "Missing or empty SARVAM_API key",
            }
        key = key.strip()

        headers = {
            "api-subscription-key": key,
            "Content-Type": "application/json",
        }

        payload = {
            "model": SARVAM_MODEL,
            "messages": [
                {"role": "system", "content": system_text},
                {"role": "user", "content": user_text},
            ],
            "max_tokens": MAX_REPLY_TOKENS,
        }

        with httpx.Client(timeout=float(TIMEOUT_SECONDS)) as client:
            response = client.post(SARVAM_URL, headers=headers, json=payload)

        status_code = response.status_code

        if status_code != 200:
            err_text = ""
            try:
                err_json = response.json()
                if isinstance(err_json, dict):
                    err_text = str(
                        err_json.get("error")
                        or err_json.get("detail")
                        or err_json.get("message")
                        or err_json
                    )
                else:
                    err_text = str(err_json)
            except Exception:
                err_text = response.text[:200]

            # Redact key if it happens to be echoed in any error string
            if key in err_text:
                err_text = err_text.replace(key, "[REDACTED]")

            return {
                "ok": False,
                "reason": f"HTTP {status_code}: {err_text}",
                "status_code": status_code,
            }

        try:
            data = response.json()
        except Exception as exc:
            return {
                "ok": False,
                "reason": f"Invalid JSON response: {str(exc)}",
                "status_code": status_code,
            }

        raw_keys = list(data.keys()) if isinstance(data, dict) else []

        content = ""
        choices = data.get("choices") if isinstance(data, dict) else None
        if choices and isinstance(choices, list) and len(choices) > 0:
            first_choice = choices[0]
            if isinstance(first_choice, dict):
                msg = first_choice.get("message")
                if isinstance(msg, dict):
                    content = msg.get("content") or ""
                elif isinstance(first_choice.get("text"), str):
                    content = first_choice.get("text") or ""

        reply = _strip_thinking(content)

        if not reply:
            return {
                "ok": False,
                "reason": "Empty reply from model",
                "status_code": status_code,
                "raw_keys": raw_keys,
            }

        result: Dict[str, Any] = {
            "ok": True,
            "text": reply,
            "tokens": data.get("usage"),
            "status_code": status_code,
            "raw_keys": raw_keys,
        }
        return result

    except httpx.TimeoutException:
        return {
            "ok": False,
            "reason": f"Request timed out after {TIMEOUT_SECONDS} seconds",
        }
    except httpx.RequestError as exc:
        err_msg = str(exc)
        if "key" in locals() and key and key in err_msg:
            err_msg = err_msg.replace(key, "[REDACTED]")
        return {
            "ok": False,
            "reason": f"Network error: {err_msg}",
        }
    except Exception as exc:
        err_msg = str(exc)
        if "key" in locals() and key and key in err_msg:
            err_msg = err_msg.replace(key, "[REDACTED]")
        return {
            "ok": False,
            "reason": f"Unexpected error: {err_msg}",
        }
