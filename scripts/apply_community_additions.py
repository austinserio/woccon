#!/usr/bin/env python3
"""Put Rebecca Fecher's additions into the dictionary without a full vocabulary sync. Restart the app afterwards."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from panel_api.db import get_session_factory, init_db  # noqa: E402
from panel_api.services.community_additions import apply_community_additions  # noqa: E402

if __name__ == "__main__":
    init_db()
    db = get_session_factory()()
    try:
        print(apply_community_additions(db))
    finally:
        db.close()
