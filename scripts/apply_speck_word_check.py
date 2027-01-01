#!/usr/bin/env python3
"""Apply the Speck words settled by a second blind reading (scripts/speck_word_check.py) to the staged
entries and the local panel database. Dry run unless --apply; both files are backed up first.

  python scripts/apply_speck_word_check.py --out data/review/speck_review_20261229 [--apply]

<out>/decide.json "settled" lists [entry index, crop id]; <out>/checked.json has the spelling both
readings agree on. <out>/extra_settled.json (optional, same shape) adds entries a person looked at.
<out>/answers_settled.json (optional) holds a reviewer's answers, [entry index, crop id, {"printed" and/or
"english"}]: a wrong meaning is replaced by the English printed under the word, and the old one kept
in `meaning_corrections`, with the part of speech cleared because it was guessed from the old meaning.
Each entry keeps the form it had (`corrections`) and its earlier check (`verification.was`).
Panel rows keep their approval status: approving stays a person's decision.
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from page_reread.apply import _key, _rel, check_staging_panel_agree  # noqa: E402
from speck_resolve_by_gloss import STAGING  # noqa: E402

METHOD = "opus_double_read_2026-12-28"
ANSWERED = "human_review_2026-12-28"
NOTE = "Spelling confirmed by two separate readings of the page; the English is printed beside it."


def bands(entries):
    """Strip number -> where that strip sits on the page, from entries that already have one."""
    out = {}
    for e in entries:
        s = e.get("source_image") or {}
        if s.get("strip") is not None:
            out[s["strip"]] = {k: s[k] for k in ("y0", "y1", "x0", "x1")}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    raw = STAGING.read_text(encoding="utf-8")
    data = json.loads(raw)
    entries, checked = data["catawba_entries"], json.loads((a.out / "checked.json").read_text())
    settled = json.loads((a.out / "decide.json").read_text())["settled"]
    extra = a.out / "extra_settled.json"
    settled += json.loads(extra.read_text()) if extra.exists() else []
    settled = [(i, k, {}) for i, k in settled]
    answers = a.out / "answers_settled.json"
    settled += [tuple(x) for x in json.loads(answers.read_text())] if answers.exists() else []
    if len({i for i, *_ in settled}) != len(settled):
        raise SystemExit("an entry is listed twice")
    band, today, stats, plan = bands(entries), datetime.now().strftime("%Y-%m-%d"), collections.Counter(), []
    for i, k, said in settled:
        e, c = entries[i], checked[k]
        printed, method = said.get("printed") or c["printed"], ANSWERED if said else METHOD
        if (e.get("verification") or {}).get("method") in (METHOD, ANSWERED):
            stats["already applied"] += 1
            continue
        if not printed:
            raise SystemExit(f"{k} has no agreed spelling")
        old = e["catawba"]
        plan.append((_key(old, e.get("english")), i))
        if said.get("english") and said["english"] != e["english"]:
            e.setdefault("meaning_corrections", []).append({"date": today, "from": e["english"], "to": said["english"], "pos_was": e.get("pos"),
                                                            "why": f"English printed under this word on p. {c['page']}, confirmed by a reviewer"})
            e["english"], e["pos"] = said["english"], "unknown"
            stats["English corrected"] += 1
        if old != printed:
            e.setdefault("catawba_prev", old)
            e.setdefault("corrections", []).append({"date": today, "from": old, "to": printed, "rules": ["human_review" if said else "double_read"],
                                                    "why": f"{'a reviewer chose' if said.get('printed') else 'two separate readings agree on'} this spelling, p. {c['page']}"})
            e["catawba"] = printed
            stats["spelling changed"] += 1
        else:
            stats["spelling confirmed"] += 1
        e["verification"] = {"method": method, "status": "verified", "page": c["page"], "was": e.get("verification")}
        e["source_image"] = {"page": c["page"], "strip": c["strip"], "line": c["line"], **band[c["strip"]]}

    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from panel_api.db import PendingCatawbaLexicon as Row, SourceDocument, get_session_factory
    session = get_session_factory()()
    if session.bind.dialect.name != "sqlite":
        raise SystemExit("this only updates the local copy; DATABASE_URL is not a local file")
    doc = session.query(SourceDocument).filter(SourceDocument.staging_path == _rel(STAGING)).one()
    pool = collections.defaultdict(list)
    for r in session.query(Row).filter(Row.source_document_id == doc.id).order_by(Row.id):
        pool[_key(r.catawba, r.english)].append(r)
    left = collections.Counter(key for key, _ in plan)
    staged = collections.Counter(_key(e.get("catawba"), e.get("english")) for e in json.loads(raw)["catawba_entries"])
    targets = []  # resolved from the old spellings before anything is changed
    for key, i in plan:
        if not all(key):
            continue
        rows = pool[key]
        # the last settled entry of a spelling takes any spare duplicate rows with it
        left[key] -= 1
        take = len(rows) if left[key] == 0 and staged[key] == sum(k == key for k, _ in plan) else 1
        got, pool[key] = rows[:take], rows[take:]
        stats["no panel row"] += not got
        targets += [(r, entries[i]) for r in got]
    for r, e in targets:
        if r.catawba != e["catawba"].strip():
            r.catawba_prev, r.catawba = r.catawba_prev or r.catawba, e["catawba"].strip()
        if r.english != e["english"]:
            r.english, r.pos = e["english"], e["pos"]
        r.verification_status = "verified"
        r.reviewer_notes = NOTE if e["verification"]["method"] == METHOD else "Checked against the print on the review page, Dec 28, 2026."
        r.source_image = json.dumps(e["source_image"], ensure_ascii=False)
    stats["panel rows"] = len(targets)
    print(dict(stats))
    if not a.apply:
        session.rollback()
        print("dry run: nothing changed")
        return
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    b1 = ROOT / f"data/backups/catawba_staging/{STAGING.stem}.before_{METHOD}_{stamp}.json"
    b2 = ROOT / f"data/backups/woccon_before_speck_word_check_{stamp}.db"
    shutil.copy2(STAGING, b1)
    import sqlite3
    with sqlite3.connect(session.bind.url.database) as src, sqlite3.connect(b2) as dst:
        src.backup(dst)
    session.commit()
    STAGING.write_text(json.dumps(data, indent=2 if '\n  "' in raw else None, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
    print("backups:", b1.name, b2.name)
    print("check:", check_staging_panel_agree(STAGING, session))


if __name__ == "__main__":
    main()
