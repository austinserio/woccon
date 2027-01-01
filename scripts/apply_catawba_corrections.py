#!/usr/bin/env python3
"""Carry corrected Catawba spellings from the staging files to the words already in the panel. Safe to run again.

    DATABASE_URL=... python scripts/apply_catawba_corrections.py            # says what would change
    DATABASE_URL=... python scripts/apply_catawba_corrections.py --write    # changes them and runs the staging sync

The staging sync leaves an approved word's spelling alone. After a correction in the files it would keep the old spelling in
public and add the corrected one as a new waiting word, so run this right after deploying corrected files. A word keeps its
status and id. One whose spelling is still in the files is left alone: it is printed that way somewhere, and the corrected
spelling of another place comes in as a waiting word. After it, run apply_catawba_dialects.py and load_siebert_cards.py.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WAITING = ("pending", "modified")
CITED = ("source_page", "source_page_end", "source_excerpt", "source_chunk_index")


def key(catawba, english):
    return (catawba or "").strip().lower(), (english or "").strip().lower()


def earlier(e: dict) -> dict:
    """The spellings and meanings this entry of a staging file has been corrected from, with how many corrections ago.
    Not catawba_prev: that is often what an old text scan had, which can be another word's right spelling."""
    forms, glosses = {e.get("catawba"): 0}, {e.get("english"): 0}
    for name, seen, plain in (("catawba", forms, "corrections"), ("english", glosses, "meaning_corrections")):
        was = [c[name].get("from") for c in e.get("corrections") or [] if isinstance(c.get(name), dict)]
        was += [c["from"] for c in e.get(plain) or [] if isinstance(c.get("from"), str)]
        for ago, w in enumerate(reversed(was), 1):
            seen.setdefault(w, ago)
    return {key(f, g): max(a, b) for f, a in forms.items() if f for g, b in glosses.items() if g if a or b}


def place(image) -> tuple:
    image = json.loads(image) if isinstance(image, str) else image or {}
    return image.get("page"), tuple(image.get("word") or ())


def home(row, entries: list) -> dict:
    """Of several corrected entries, the one printed where the word's picture was taken, else on that page, else the first."""
    at = place(row.source_image)
    return next((e for e in entries if place(e.get("source_image")) == at), None) or \
        next((e for e in entries if place(e.get("source_image"))[0] == at[0]), entries[0])


def cite(row, e: dict) -> bool:
    """Give the row the page this entry is on. True if it had another."""
    was = [getattr(row, name) for name in CITED]
    for name in CITED:
        setattr(row, name, e.get(name))
    return was != [e.get(name) for name in CITED]


def carry(rows: list, entries: list) -> tuple[list, list, list]:
    """Correct the rows of one source in place. Returns (row, old spelling, old meaning) for each one changed, the rows to
    delete because another row now says the same, and those that keep their spelling but cited the page of a corrected one."""
    now, before, moved = {}, collections.defaultdict(list), []
    for e in entries:
        now.setdefault(key(e.get("catawba"), e.get("english")), e)     # the first, as in the staging sync
        for k, ago in earlier(e).items():
            before[k].append((ago, e))
    held, changed, double = collections.defaultdict(list), [], []
    for r in rows:
        held[key(r.catawba, r.english)].append(r)
    for r in sorted(rows, key=lambda r: r.status in WAITING):       # settled words first, so that they are the ones kept
        k = key(r.catawba, r.english)
        if r in double or k not in before or r.verification_status == "reviewed":   # a person's check outranks the file
            continue
        if k in now:
            if cite(r, now[k]):
                moved.append(r)
            continue
        last = min(ago for ago, _ in before[k])
        e = home(r, [e for ago, e in before[k] if ago == last])
        new = key(e["catawba"], e["english"])
        others = [o for o in held[new] if o is not r and o not in double]
        if r.status in WAITING and others:
            double.append(r)
            continue
        if any(o.status not in WAITING or o.verification_status == "reviewed" for o in others):  # two settled words became one
            if all(o.status == r.status for o in others):
                double.append(r)
            continue
        double += others
        changed.append((r, r.catawba, r.english))
        r.catawba_prev, r.catawba, r.english = r.catawba, e["catawba"].strip(), e["english"].strip()
        r.source_image = json.dumps(e["source_image"], ensure_ascii=False) if e.get("source_image") else r.source_image
        cite(r, e)
        held[new].append(r)
    return changed, double, moved


def main() -> None:
    from panel_api.db import PendingCatawbaLexicon, SourceDocument, get_session_factory
    from panel_api.services.staging_sync import sync_staging_from_filesystem

    write, db = "--write" in sys.argv[1:], get_session_factory()()
    for doc in db.query(SourceDocument).filter(SourceDocument.staging_path.isnot(None)).order_by(SourceDocument.staging_path):
        path = ROOT / doc.staging_path
        rows = db.query(PendingCatawbaLexicon).filter_by(source_document_id=doc.id).order_by(PendingCatawbaLexicon.id).all()
        if not rows or not path.is_file():
            continue
        changed, double, moved = carry(rows, json.loads(path.read_text(encoding="utf-8")).get("catawba_entries") or [])
        if changed or double or moved:
            print(doc.title, dict(collections.Counter(r.status for r, *_ in changed)), "corrected,", len(double), "doubles removed,", len(moved), "page references fixed")
        for r in double:
            db.delete(r)
    if write:
        db.flush()
        print(sync_staging_from_filesystem(db))  # saves both together
    else:
        db.rollback()
        print("nothing saved (add --write)")
    db.close()


if __name__ == "__main__":
    main()
