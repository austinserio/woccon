#!/usr/bin/env python3
"""Apply a reviewed set of rule corrections to the panel database and rules_unified.json.

    python scripts/apply_rule_review.py                 # dry run: say what would change
    python scripts/apply_rule_review.py --write         # back up, then apply

The corrections file (woccon_language/rule_corrections/<date>.json) matches rules by their OLD TEXT, not by
id, so the same file works on any copy of the database (ids differ between the Mac and the server). A rule
that is already corrected is skipped, so a second run changes nothing. A rule found in neither its old nor
its new wording is reported and left alone: someone may have edited it.

rules_unified.json = the hand-kept rules in rules.json + the panel's notes, so its base part is refreshed
from rules.json. The correspondence registry is then rebuilt from it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LANG = ROOT / "woccon_language"
UNIFIED = LANG / "rules_unified.json"
REGISTRY = LANG / "correspondences/registry.json"
CURATED = LANG / "correspondences/rudes_segment_rules.json"
NOTE_KEY = {c: f"community_{c}_notes" for c in ("grammar", "pronunciation", "cultural")}


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def fix_notes(doc, corr):
    """Correct the notes in rules_unified.json. Returns (changed, not found)."""
    changed, missing = 0, []
    for c in corr["changes"]:
        notes = doc[NOTE_KEY[c["category"]]]
        hit = next((n for n in notes if n["text"].strip() == c["old"].strip()), None)
        if hit is None:
            done = next((n for n in notes if n["text"] == c["new"]), None)
            if c["new"] and done is None:
                missing.append(c["old"][:80])
            elif done and any(done.get(k) != v for k, v in c.get("source", {}).items()):
                done.update(c["source"])
                changed += 1
            continue
        if c["new"] is None:
            notes.remove(hit)
        elif hit["text"] == c["new"] and all(hit.get(k) == v for k, v in c.get("source", {}).items()):
            continue        # only the quoted passage was wrong, and it is already right
        else:
            hit.update(text=c["new"], **c.get("source", {}))
        changed += 1
    for a in corr["add"]:
        notes = doc[NOTE_KEY[a["category"]]]
        own = a.get("fields", {})       # what must not be copied from the neighbouring rule
        done = next((n for n in notes if n["text"] == a["text"]), None)
        if done:
            if any(done.get(k) != v for k, v in own.items()):
                done.update(own)
                changed += 1
            continue
        i = next((i for i, n in enumerate(notes) if n["text"] == a["after"]), len(notes) - 1)
        notes.insert(i + 1, {**notes[i], "text": a["text"], "source_excerpt": a["source_excerpt"], **own})
        changed += 1
    return changed, missing


def close_waiting(db, corr):
    """Settle the waiting rules named in `close`, matched by a mark of their text. Returns (closed, not found)."""
    from panel_api.db import PendingRule

    rows = {}
    for r in db.query(PendingRule).all():
        rows.setdefault(hashlib.sha1(r.content.strip().encode()).hexdigest(), []).append(r)
    closed, missing = 0, []
    for c in corr.get("close", []):
        if c["sha1"] not in rows:
            missing.append(c["starts"])
        for r in rows.get(c["sha1"], []):
            if r.status == "pending":
                r.status = c["status"]
                r.reviewer_notes = f"{r.reviewer_notes or ''} rule review {corr['date']}: {c['item']}".strip()
                closed += 1
    return closed, missing


def fix_db(db, corr):
    from panel_api.db import CanonicalRule as Rule, PendingRule, SourceDocument
    from panel_api.services.duplicates import normalize_text

    def of_type(kind):      # for a source with no link, such as Rebecca Fecher's list
        doc = db.query(SourceDocument).filter(SourceDocument.source_type == kind).first()
        if doc is None:
            raise SystemExit(f"no {kind} document yet: run scripts/apply_community_additions.py first")
        return doc.id

    changed, missing = 0, []
    rows, doc_of = {}, {}
    for r in db.query(Rule).all():
        doc_of.setdefault(r.source_url, r.source_document_id)
        rows.setdefault((r.category, r.content.strip()), []).append(r)
    for r in db.query(PendingRule).all():       # a rule can come from a document no approved rule came from yet
        doc_of.setdefault(r.source_url, r.source_document_id)
    for c in corr["changes"]:
        hits = rows.get((c["category"], c["old"].strip()), [])
        if not hits and c["new"]:
            done = rows.get((c["category"], c["new"]), [])
            if not done:
                missing.append(c["old"][:80])
            hits = [r for r in done if any(getattr(r, k) != v for k, v in c.get("source", {}).items())]
        for r in hits:
            if c["new"] is None:
                db.delete(r)
            elif r.content == c["new"] and all(getattr(r, k) == v for k, v in c.get("source", {}).items()):
                continue
            else:
                r.content, r.content_normalized = c["new"], normalize_text(c["new"])
                for k, v in c.get("source", {}).items():
                    if k == "source_url" and v != r.source_url:
                        r.source_document_id = doc_of.get(v)
                    setattr(r, k, v)
            changed += 1
    for a in corr["add"]:
        own = {k: v for k, v in a.get("fields", {}).items() if hasattr(Rule, k)}       # citations are only in the file
        done = rows.get((a["category"], a["text"]), [])
        for r in done:
            if any(getattr(r, k) != v for k, v in own.items()):
                for k, v in own.items():
                    setattr(r, k, v)
                changed += 1
        if done:
            continue
        src = (rows.get((a["category"], a["copy_source_from"].strip())) or [None])[0]
        after = src.sort_order if src else max((r[0].sort_order for r in rows.values()), default=0)
        for r in db.query(Rule).filter(Rule.category == a["category"], Rule.sort_order > after):
            r.sort_order += 1
        db.add(Rule(**{"category": a["category"], "content": a["text"], "content_normalized": normalize_text(a["text"]),
                       "sort_order": after + 1, "source_excerpt": a["source_excerpt"], "grammar_domain": a["grammar_domain"],
                       "pos_tag": a["pos_tag"], "provenance_status": "verified",
                       "source_url": src.source_url if src else None,
                       "source_document_id": src.source_document_id if src else None, **own,
                       **({"source_document_id": doc_of.get(own["source_url"])} if "source_url" in own else {}),
                       **({"source_document_id": of_type(a["source_type"])} if "source_type" in a else {})}))
        changed += 1
    return changed, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corrections", type=Path, default=max((LANG / "rule_corrections").glob("*.json")))
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    os.chdir(ROOT)
    corr = json.loads(args.corrections.read_text(encoding="utf-8"))

    from sqlalchemy import text
    from panel_api.config import get_settings
    from panel_api.db import get_session_factory

    url = get_settings().database_url
    doc = json.loads(UNIFIED.read_text(encoding="utf-8"))
    base = json.loads((LANG / "rules.json").read_text(encoding="utf-8"))
    doc = {**base, **{k: v for k, v in doc.items() if k.startswith("community_") or k == "source_note"}}
    n_notes, miss_notes = fix_notes(doc, corr)

    if args.write:
        out = ROOT / "data/backups" / f"rule_review_{datetime.now():%Y%m%d_%H%M%S}"
        out.mkdir(parents=True)
        for p in (UNIFIED, REGISTRY):
            shutil.copy2(p, out / p.name)
        if url.startswith("sqlite"):
            import sqlite3
            with sqlite3.connect(url.split("///", 1)[1]) as a, sqlite3.connect(out / "woccon.db") as b:
                a.backup(b)
        print("backup:", out.relative_to(ROOT))

    db = get_session_factory()()
    try:
        if args.write and not url.startswith("sqlite"):
            rows = [dict(r._mapping) for r in db.execute(text("select * from canonical_rules"))]
            (out / "canonical_rules.json").write_text(json.dumps(rows, default=str, ensure_ascii=False), encoding="utf-8")
        n_db, miss_db = fix_db(db, corr)
        n_closed, miss_closed = close_waiting(db, corr)
        print(f"waiting rules closed: {n_closed}")
        print(f"database rules changed: {n_db}   notes in rules_unified.json changed: {n_notes}")
        for where, miss in (("database", miss_db), ("rules_unified.json", miss_notes), ("the waiting rules", miss_closed)):
            for m in miss:
                print(f"  NOT FOUND in {where}, left alone: {m}...")
        if not args.write:
            db.rollback()
            print("dry run, nothing written")
            return
        dump(UNIFIED, doc)
        for cmd in (["tag_rule_kinds.py", "--from-json", CURATED], ["upgrade_correspondence_registry.py", "--from-json", CURATED]):
            subprocess.run([sys.executable, str(ROOT / "scripts" / cmd[0]), *map(str, cmd[1:])], check=True, stdout=subprocess.DEVNULL)
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
