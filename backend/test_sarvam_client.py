"""Test script for Sarvam AI client.

Makes exactly ONE real call.
Never prints or logs the key.
Tests the failure path with blanked key.
"""

import sys
from ml.sarvam_client import (
    SARVAM_MODEL,
    _get_api_key,
    ask_sarvam,
)


def main():
    # 1. Check whether key is present
    key = _get_api_key()
    key_present = "yes" if bool(key and key.strip()) else "no"
    print(f"Key present: {key_present}")
    print(f"Model: {SARVAM_MODEL}")

    # 2. Exactly ONE real call
    result = ask_sarvam(
        system_text="Answer in one short sentence.",
        user_text="Say hello to a farmer.",
    )

    http_status = result.get("status_code", "N/A")
    print(f"HTTP status: {http_status}")

    if result.get("ok"):
        print(f"Reply text: {result.get('text')}")
        print(f"Token usage: {result.get('tokens')}")
        print(f"Raw JSON response keys: {result.get('raw_keys')}")
    else:
        print(f"Call failed: {result.get('reason')}")
        if "raw_keys" in result:
            print(f"Raw JSON response keys: {result.get('raw_keys')}")

    # 3. Test failure path without any network call (blanked key)
    fail_result = ask_sarvam(
        system_text="Answer in one short sentence.",
        user_text="Say hello to a farmer.",
        api_key="",
    )
    print(
        f"Failure test (blanked key): ok={fail_result.get('ok')}, reason='{fail_result.get('reason')}'"
    )


if __name__ == "__main__":
    main()
