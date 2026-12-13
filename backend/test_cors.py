"""Tests for CORS preflight (OPTIONS) configuration on backend/main.py.

Usage:
    /Users/sathivik/myenv/bin/python backend/test_cors.py
"""

import importlib
import os
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import main  # noqa: E402


def main_test() -> int:
    # 1. Default origins (when CORS_ORIGINS is unset)
    with patch.dict(os.environ, {"CORS_ORIGINS": ""}):
        importlib.reload(main)
        client = TestClient(main.app)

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
        print(f"  PASSED: default PUT preflight from http://localhost:3000 -> 200 ({allow_methods}).")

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

    # 2. Custom CORS_ORIGINS env var (comma-separated)
    with patch.dict(
        os.environ,
        {"CORS_ORIGINS": "https://app.riego.example, https://riego.example/"},
    ):
        importlib.reload(main)
        client_custom = TestClient(main.app)

        resp_custom = client_custom.options(
            "/fields/1/alert-settings",
            headers={
                "Origin": "https://app.riego.example",
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert resp_custom.status_code == 200
        assert resp_custom.headers.get("access-control-allow-origin") == "https://app.riego.example"

        resp_local = client_custom.options(
            "/fields/1/alert-settings",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "PUT",
            },
        )
        assert "access-control-allow-origin" not in resp_local.headers
        assert resp_local.status_code == 400
        print("  PASSED: custom CORS_ORIGINS allowed and unconfigured origins rejected.")

    importlib.reload(main)
    return 0


if __name__ == "__main__":
    sys.exit(main_test())
