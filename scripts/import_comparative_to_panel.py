#!/usr/bin/env python3
"""Load the Comparative page's word sets and sounds into the panel database (DATABASE_URL). --dry-run only counts them."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from panel_api.db import get_session_factory, init_db  # noqa: E402
from panel_api.services.comparative_import import import_comparative_all, page_sets, page_sounds  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    if parser.parse_args().dry_run:
        print(f"{len(page_sets())} word sets, {len(page_sounds())} sounds")
        return 0
    init_db()
    db = get_session_factory()()
    try:
        result = import_comparative_all(db)
        db.commit()
        print(result)
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
