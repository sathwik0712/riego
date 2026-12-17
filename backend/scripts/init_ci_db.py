"""Initialize an empty TimescaleDB database for CI tests.

Creates the timescaledb extension, creates all SQLAlchemy tables via
Base.metadata.create_all(bind=engine), and converts sensor_readings and
weather_readings to TimescaleDB hypertables—matching backend/main.py startup.
"""

import sys
from pathlib import Path

from sqlalchemy import text

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from database import Base, engine  # noqa: E402
import models  # noqa: F401, E402


def main() -> None:
    """Create extension, tables, and hypertables."""
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb;"))

    Base.metadata.create_all(bind=engine)

    for table_name, time_col in (
        ("sensor_readings", "time"),
        ("weather_readings", "recorded_at"),
    ):
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"SELECT create_hypertable('{table_name}', '{time_col}', if_not_exists => TRUE);"
                )
            )

    print("CI database schema and hypertables initialized.")


if __name__ == "__main__":
    main()
