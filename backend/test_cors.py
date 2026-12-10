"""Tests for CORS preflight (OPTIONS) configuration on backend/main.py.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_cors.py
"""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from main import app


def main() -> int:
    client = TestClient(app)

    # 1. Allowed origin + PUT preflight -> 200 with PUT in access-control-allow-methods
    resp_ok = client.options(
        "/fields/1/alert-settings",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert resp_ok.status_code == 200, f"Expected 200, got {resp_ok.status_code}: {resp_ok.text}"
    assert resp_ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    allow_methods = resp_ok.headers.get("access-control-allow-methods", "")
    assert "PUT" in [m.strip().upper() for m in allow_methods.split(",")], (
        f"PUT missing from access-control-allow-methods: {allow_methods}"
    )
    print(f"  PASSED: PUT preflight from http://localhost:3000 -> 200 ({allow_methods}).")

    # 2. Disallowed origin -> 400 or no access-control-allow-origin header
    resp_bad = client.options(
        "/fields/1/alert-settings",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert "access-control-allow-origin" not in resp_bad.headers
    assert resp_bad.status_code == 400
    print(f"  PASSED: disallowed origin rejected -> {resp_bad.status_code}, no allow-origin header.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
