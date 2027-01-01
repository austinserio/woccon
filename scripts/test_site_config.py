#!/usr/bin/env python3
"""The public site-config endpoint: Google Analytics ID on, off, or refused."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from panel_api.config import get_settings
from panel_api.routes import site_config

app = FastAPI()
app.include_router(site_config.router, prefix="/api")
client = TestClient(app)

CASES = [
    ("", None),
    ("G-ABC123DEF4", "G-ABC123DEF4"),
    (" g-abc123def4 ", "G-ABC123DEF4"),
    ("UA-12345-1", None),
    ('G-ABC1"><script>', None),
]

for value, expected in CASES:
    os.environ["GA_MEASUREMENT_ID"] = value
    get_settings.cache_clear()
    response = client.get("/api/site-config")
    assert response.status_code == 200, response.text
    assert response.json() == {"ga_measurement_id": expected}, (value, response.json())

print(f"ok: {len(CASES)} site-config cases")
