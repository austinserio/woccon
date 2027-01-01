#!/usr/bin/env python3
"""Save Catawba words checked one by one against the page image, for any source, to the staged entries
and the local panel database. Dry run unless --apply; every file changed is backed up first.

  python scripts/apply_catawba_word_check.py data/review/<name>/settled.json [--apply]

settled.json is a list, one item per staged entry:
  {"file": staging path, "index": entry number, "was": [form, meaning] as they stand now,
   "printed": form on the page, "english": meaning printed for it, "page", "method", "why",
   "image": {"page","strip","y0","y1","x0","x1"} (optional)}
or {"file", "index", "was", "drop": why this isn't a Catawba word, "method"}.

The old form and meaning are kept (`corrections`, `meaning_corrections`, `verification.was`), and the part
of speech is cleared when the meaning changes, because it was guessed from the old one. Panel rows
keep their approval status: approving, or removing a row that isn't a word, stays a person's decision.
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]

from page_reread.apply import _key, check_staging_panel_agree  # noqa: E402

NOT_A_WORD = "not_a_catawba_word"


def change_entry(e, s, today):
    """Update one staged entry in place. Returns what changed."""
    did, old = [], e.get("verification")
    if s.get("drop"):
        e["verification"] = {"method": s["method"], "status": NOT_A_WORD, "why": s["drop"], "was": old}
        return ["set aside"]
    page, printed, english = s["page"], s["printed"], s["english"]
    if english != e["english"]:
        e.setdefault("meaning_corrections", []).append({"date": today, "from": e["english"], "to": english, "pos_was": e.get("pos"), "why": s["why"]})
        e["english"], e["pos"] = english, "unknown"
        did.append("meaning corrected")
    if printed != e["catawba"]:
        e.setdefault("catawba_prev", e["catawba"])
        e.setdefault("corrections", []).append({"date": today, "from": e["catawba"], "to": printed, "rules": [s["method"]], "why": s["why"]})
        e["catawba"] = printed
        did.append("spelling corrected")
    e["verification"] = {"method": s["method"], "status": "verified", "page": page, "was": old}
    if s.get("image"):
        e["source_image"] = s["image"]
    return did or ["confirmed as it was"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("settled", type=Path)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    items = json.loads(a.settled.read_text(encoding="utf-8"))
    if len({(s["file"], s["index"]) for s in items}) != len(items):
        raise SystemExit("an entry is listed twice")
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from panel_api.db import PendingCatawbaLexicon as Row, SourceDocument, get_session_factory
    session = get_session_factory()()
    if session.bind.dialect.name != "sqlite":
        raise SystemExit("this only updates the local copy; DATABASE_URL is not a local file")
    today, stats, files = datetime.now().strftime("%Y-%m-%d"), collections.Counter(), {}
    for name in sorted({s["file"] for s in items}):
        raw = (ROOT / name).read_text(encoding="utf-8")
        data = json.loads(raw)
        entries, mine = data["catawba_entries"], [s for s in items if s["file"] == name]
        doc = session.query(SourceDocument).filter(SourceDocument.staging_path == name).one()
        rows, listed = collections.defaultdict(list), collections.defaultdict(list)
        for r in session.query(Row).filter(Row.source_document_id == doc.id).order_by(Row.id):
            rows[_key(r.catawba, r.english)].append(r)
        for i, e in enumerate(entries):
            listed[_key(e.get("catawba"), e.get("english"))].append(i)
        for s in mine:
            now = [entries[s["index"]][k] for k in ("catawba", "english")]
            if now != s["was"] or (entries[s["index"]].get("verification") or {}).get("method") == s["method"]:
                raise SystemExit(f"{name} entry {s['index']} has changed since this list was made, or was already saved: nothing done")
        pairs = []  # found from the old spellings, before anything is changed
        for s in mine:
            key = _key(*s["was"])
            got, spots = rows[key], listed[key]
            if len(got) == len(spots):
                pairs.append((got[spots.index(s["index"])], s))
            elif len(got) == 1 and all(any(t["index"] == i for t in mine) for i in spots):
                pairs.append((got[0], s))
            else:
                raise SystemExit(f"{name} entry {s['index']}: {len(got)} panel rows for {len(spots)} entries")
        for s in mine:
            for d in change_entry(entries[s["index"]], s, today):
                stats[d] += 1
        for r, s in pairs:
            e = entries[s["index"]]
            if r.catawba != e["catawba"].strip():
                r.catawba_prev, r.catawba = r.catawba_prev or r.catawba, e["catawba"].strip()
            if r.english != e["english"]:
                r.english, r.pos = e["english"], e["pos"]
            r.verification_status = e["verification"]["status"]
            r.reviewer_notes = f"Not a Catawba word: {s['drop']}" if s.get("drop") else s["why"]
            r.source_image = json.dumps(e["source_image"], ensure_ascii=False) if e.get("source_image") else r.source_image
        stats["panel rows"] += len({r.id for r, _ in pairs})
        files[name] = (raw, data)
    print(dict(stats))
    if not a.apply:
        session.rollback()
        print("dry run: nothing changed")
        return
    keep = ROOT / f"data/backups/catawba_word_check_{datetime.now():%Y%m%d%H%M%S}"
    keep.mkdir(parents=True)
    for name in files:
        shutil.copy2(ROOT / name, keep)
    with sqlite3.connect(session.bind.url.database) as src, sqlite3.connect(keep / "woccon.db") as dst:
        src.backup(dst)
    session.commit()
    for name, (raw, data) in files.items():
        (ROOT / name).write_text(json.dumps(data, indent=2 if '\n  "' in raw else None, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
        print(Path(name).name[:60], check_staging_panel_agree(ROOT / name, session))
    print("backup:", keep.relative_to(ROOT))


if __name__ == "__main__":
    main()
