"""One-off script to sync alerts for every field using only saved database data.

Does not fetch weather or call any external API.
Usage:
    /Users/sathivik/myenv/bin/python backend/run_alerts_once.py
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models  # noqa: E402
from database import SessionLocal  # noqa: E402
from services.alerts import sync_alerts_for_field  # noqa: E402


def main() -> int:
    db = SessionLocal()
    total_created = 0
    total_resolved = 0
    total_errors = 0

    try:
        fields = db.query(models.Field).order_by(models.Field.id.asc()).all()
        for field in fields:
            label = f"Field {field.id}" + (f" ({field.nickname})" if field.nickname else "")
            try:
                res = sync_alerts_for_field(db, field)
                if res.get("error"):
                    total_errors += 1
                    print(f"  {label}: error")
                else:
                    created = res.get("created", [])
                    resolved = res.get("resolved", [])
                    total_created += len(created)
                    total_resolved += len(resolved)
                    print(f"  {label}: created={created}, resolved={resolved}")
            except Exception as exc:
                total_errors += 1
                print(f"  {label}: failed ({exc.__class__.__name__})")

        print(
            f"\nTotal across {len(fields)} fields: "
            f"{total_created} created, {total_resolved} resolved, {total_errors} errors."
        )
    finally:
        db.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
