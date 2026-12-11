"""Manual one-shot script to send ONE real test SMS via Fast2SMS.

Usage (from backend/):
    /Users/sathivik/myenv/bin/python scripts/send_test_sms.py 9876543210
    /Users/sathivik/myenv/bin/python scripts/send_test_sms.py 9876543210 --yes
"""

import argparse
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from services.sms import normalize_phone, send_sms  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Send one real test SMS via Fast2SMS.")
    parser.add_argument("phone", help="10-digit Indian mobile number")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Actually send the SMS (without --yes, only prints a dry-run notice).",
    )
    args = parser.parse_args()

    clean = normalize_phone(args.phone)
    if clean is None:
        print("Invalid phone number. Provide a 10-digit Indian mobile number.")
        return 1

    last4 = clean[-4:]
    message = "Riego: test SMS alerts are working."

    if not args.yes:
        print(f"Dry run: would send 1 SMS to ***{last4}: {message!r}")
        print("Pass --yes to actually send.")
        return 0

    ok = send_sms(clean, message)
    print(f"SMS to ***{last4}: {'sent' if ok else 'failed'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
