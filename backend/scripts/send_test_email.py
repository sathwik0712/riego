"""Manual one-shot script to send ONE real test email via Brevo.

Usage (from backend/):
    /Users/sathivik/myenv/bin/python scripts/send_test_email.py supervisor@example.com
    /Users/sathivik/myenv/bin/python scripts/send_test_email.py supervisor@example.com --yes
"""

import argparse
import re
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from services.email_alerts import mask_email, send_email  # noqa: E402

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def main() -> int:
    parser = argparse.ArgumentParser(description="Send one real test email via Brevo.")
    parser.add_argument("email", help="Recipient email address")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Actually send the email (without --yes, only prints a dry-run notice).",
    )
    args = parser.parse_args()

    clean = (args.email or "").strip().lower()
    if not clean or not EMAIL_RE.match(clean):
        print("Invalid email address.")
        return 1

    masked = mask_email(clean)
    subject = "Riego alert: Test Field - Soil very dry"
    body = (
        "Soil moisture is 20% and needs at least 50%.\n\n"
        "Recommended action: Water this field soon so the crop stays healthy.\n"
        "Time: test\n\n"
        "This is an automatic message from Riego."
    )

    if not args.yes:
        print(f"Dry run: would send 1 email to {masked} with subject {subject!r}")
        print("Pass --yes to actually send.")
        return 0

    ok = send_email(clean, subject, body)
    print(f"Email to {masked}: {'sent' if ok else 'failed'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
