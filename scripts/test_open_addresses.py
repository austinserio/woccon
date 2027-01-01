#!/usr/bin/env python3
"""Nobody without a sign-in or the admin secret can change anything or reach the admin addresses."""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ.update(DATABASE_URL="sqlite://", INGEST_DRIVE_SECRET="", VERIFY_TOKEN="verify", PAGE_ACCESS_TOKEN="page")

from fastapi.testclient import TestClient  # noqa: E402

import app as site  # noqa: E402

SECRET_ADDRESSES = [
    ("POST", "/admin/ingest-drive"),
    ("GET", "/admin/ingest-drive/status"),
    ("POST", "/admin/reload-language"),
    ("POST", "/admin/extract-document"),
    ("GET", "/webhook-debug"),
    ("POST", "/webhook-test"),
]
# Open on purpose: signing in, invitations, password resets, and talking to the bot.
OPEN_CHANGES = {
    ("POST", "/webhook"),
    ("POST", "/message"),
    ("POST", "/api/chat"),
}
OPEN_AUTH = re.compile(r"^/api/auth/(login|login/json|accept-invite|forgot-password|reset-password)$")

client = TestClient(site.app, raise_server_exceptions=False)  # no startup: nothing is loaded or changed


def call(method, path, **kw):
    return client.request(method, path, **kw).status_code


def main():
    for method, path in SECRET_ADDRESSES:
        assert call(method, path) == 403, (path, "must be off while no secret is set")
        assert call(method, path, params={"secret": ""}) == 403, path
    os.environ["INGEST_DRIVE_SECRET"] = "right-secret"
    for method, path in SECRET_ADDRESSES:
        assert call(method, path) == 401, path
        assert call(method, path, headers={"X-Ingest-Secret": "wrong"}) == 401, path
    good = {"X-Ingest-Secret": "right-secret"}
    assert call("GET", "/admin/ingest-drive/status", headers=good) == 200
    assert call("POST", "/webhook-test", headers=good, json={}) == 200
    os.environ["INGEST_DRIVE_SECRET"] = ""
    print(f"ok: {len(SECRET_ADDRESSES)} admin addresses refuse everyone without the secret")

    checked, wrong = 0, []
    for path, methods in site.app.openapi()["paths"].items():
        for method in (m.upper() for m in methods):
            if method in ("GET", "HEAD") or (method, path) in OPEN_CHANGES or OPEN_AUTH.match(path):
                continue
            checked += 1
            status = call(method, re.sub(r"\{[^}]+\}", "1", path))
            if status not in (401, 403):
                wrong.append((method, path, status))
    assert not wrong, wrong
    assert checked > 20, checked
    print(f"ok: all {checked} addresses that change something need a sign-in")


if __name__ == "__main__":
    main()
