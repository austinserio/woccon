#!/usr/bin/env python3
"""Mark which Catawba words are Saraw (panel_api/services/catawba_dialect.py). Safe to run again; changes only the two dialect columns.

    DATABASE_URL=... python scripts/apply_catawba_dialects.py            # counts only
    DATABASE_URL=... python scripts/apply_catawba_dialects.py --write
"""
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from panel_api.db import PendingCatawbaLexicon, SourceDocument, _ensure_dialect_columns, get_session_factory  # noqa: E402
from panel_api.services.catawba_dialect import classify  # noqa: E402
from panel_api.services.siebert_cards import SIGNED_IN  # noqa: E402

write = "--write" in sys.argv[1:]
_ensure_dialect_columns()
db = get_session_factory()()
staged = {(e["catawba"], e["english"]): e.get("dialect_or_recorder") or ""
          for f in sorted((ROOT / "woccon_language/catawba_staging").glob("*.json"))
          for e in json.loads(f.read_text(encoding="utf-8")).get("catawba_entries", [])}
titles = {d.id: d.title or "" for d in db.query(SourceDocument)}
counts, changed = collections.Counter(), 0
for r in db.query(PendingCatawbaLexicon).filter(PendingCatawbaLexicon.status != SIGNED_IN):  # those are marked when loaded
    got = classify(r.catawba, r.english, titles.get(r.source_document_id, ""), json.loads(r.source_image) if r.source_image else None,
                   staged.get((r.catawba, r.english), ""), r.source_excerpt or "")
    counts["approved" if r.status == "approved" else "other", got[0] or "unmarked"] += 1
    if (r.dialect, r.dialect_why) != got:
        changed += 1
        r.dialect, r.dialect_why = got
for k, n in sorted(counts.items()):
    print(*k, n)
if write:
    db.commit()
else:
    db.rollback()
print(changed, "rows changed" if write else "rows would change (add --write)")
