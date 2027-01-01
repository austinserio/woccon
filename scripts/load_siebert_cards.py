#!/usr/bin/env python3
"""Put Siebert's cards in the dictionary for people who are signed in (panel_api/services/siebert_cards.py). Safe to run again.

    DATABASE_URL=... python scripts/load_siebert_cards.py            # counts only
    DATABASE_URL=... python scripts/load_siebert_cards.py --write
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from panel_api.db import _ensure_dialect_columns, get_session_factory  # noqa: E402
from panel_api.services.siebert_cards import load  # noqa: E402

write = "--write" in sys.argv[1:]
_ensure_dialect_columns()
db = get_session_factory()()
print(load(db), "saved" if write else "nothing saved (add --write)")
db.commit() if write else db.rollback()
