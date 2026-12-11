"""Dev helper to add or remove 3 sample active alerts for UI testing.

Usage (from backend/):
    /Users/sathivik/myenv/bin/python scripts/sample_alerts.py add
    /Users/sathivik/myenv/bin/python scripts/sample_alerts.py remove
"""

import argparse
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import models  # noqa: E402
from alerts_config import ALERT_SENTENCES  # noqa: E402
from database import SessionLocal  # noqa: E402

SAMPLE_MARKER = "[SAMPLE]"


def add_samples() -> int:
    db = SessionLocal()
    try:
        field = db.query(models.Field).order_by(models.Field.id.asc()).first()
        if field is None:
            print("No fields found in database.")
            return 1

        field_name = field.nickname or f"Field {field.id}"

        sample_rows = [
            models.Alert(
                farmer_id=field.farmer_id,
                field_id=field.id,
                alert_type="over_watering",
                severity="warning",
                message=(
                    ALERT_SENTENCES["over_watering_wet"]["message"].format(
                        field_name=field_name,
                        moisture=88,
                        upper_limit=70,
                    )
                    + f" {SAMPLE_MARKER}"
                ),
                action=ALERT_SENTENCES["over_watering_wet"]["action"],
                params={
                    "reason": "wet",
                    "moisture": 88,
                    "upper_limit": 70,
                    "minutes_24h": 45,
                    "sessions_24h": 1,
                },
                status="active",
            ),
            models.Alert(
                farmer_id=field.farmer_id,
                field_id=field.id,
                alert_type="over_watering",
                severity="warning",
                message=(
                    ALERT_SENTENCES["over_watering_too_much"]["message"].format(
                        field_name=field_name,
                        minutes_24h=130,
                        sessions_24h=3,
                    )
                    + f" {SAMPLE_MARKER}"
                ),
                action=ALERT_SENTENCES["over_watering_too_much"]["action"],
                params={
                    "reason": "too_much",
                    "moisture": None,
                    "upper_limit": None,
                    "minutes_24h": 130,
                    "sessions_24h": 3,
                },
                status="active",
            ),
            models.Alert(
                farmer_id=field.farmer_id,
                field_id=field.id,
                alert_type="drought_risk",
                severity="warning",
                message=(
                    ALERT_SENTENCES["drought_risk"]["message"].format(
                        field_name=field_name,
                        moisture=42,
                        dry_limit=35,
                    )
                    + f" {SAMPLE_MARKER}"
                ),
                action=ALERT_SENTENCES["drought_risk"]["action_with_duration"].format(
                    duration_minutes=30
                ),
                params={
                    "moisture": 42,
                    "dry_limit": 35,
                    "drop_6h": 4,
                    "duration_minutes": 30,
                },
                status="active",
            ),
        ]

        db.add_all(sample_rows)
        db.commit()
        for row in sample_rows:
            db.refresh(row)

        ids = [row.id for row in sample_rows]
        print(f"Added 3 sample alerts for '{field_name}' (field_id={field.id}): ids={ids}")
        return 0
    finally:
        db.close()


def remove_samples() -> int:
    db = SessionLocal()
    try:
        deleted = (
            db.query(models.Alert)
            .filter(models.Alert.message.contains(SAMPLE_MARKER))
            .delete(synchronize_session=False)
        )
        db.commit()
        print(f"Deleted {deleted} sample alert(s).")
        return 0
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Add or remove sample alerts for UI testing.")
    parser.add_argument("command", choices=["add", "remove"])
    args = parser.parse_args()
    if args.command == "add":
        return add_samples()
    return remove_samples()


if __name__ == "__main__":
    sys.exit(main())
