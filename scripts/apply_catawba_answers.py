#!/usr/bin/env python3
"""Carry people's decisions on Catawba words from the panel into the staging files, which the word engine reads.

  python scripts/apply_catawba_answers.py answers.json           # says what would change
  python scripts/apply_catawba_answers.py answers.json --apply

answers.json is what an admin gets from GET /api/catawba-review/export. Corrected spellings and meanings replace the old ones
(kept in catawba_prev and `corrections`), checked words are marked "reviewed", and rejected ones are marked so that the engine
leaves them out. An answer whose word can't be found in its file, or has changed since, is listed and not applied.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = {"match": "reviewed", "form": "reviewed", "edit": "reviewed", "not_catawba": "not_a_catawba_word", "rejected": "rejected", "duplicate": "rejected"}


def key(catawba, english):
    return (catawba or "").strip().lower(), (english or "").strip().lower()


def apply_answers(entries, answers):
    """Update the entries of one staging file in place. Returns (what happened, answers that found no word)."""
    by_key, did, lost = collections.defaultdict(list), collections.Counter(), []
    for e in entries:
        by_key[key(e.get("catawba"), e.get("english"))].append(e)
    for a in answers:
        status = STATUS.get(a["verdict"])
        if not status:  # "wrong" and "unsure" settle nothing
            continue
        was, now = key(a["before"]["catawba"], a["before"]["english"]), key(a["catawba"], a["english"])
        found = by_key.get(was) or by_key.get(now)
        if not found:
            lost.append(a)
            continue
        for e in list(found):
            v = e.get("verification") if isinstance(e.get("verification"), dict) else {}
            if v.get("answer") == a["id"]:
                did["already applied"] += 1
                continue
            if status == "reviewed":
                change = {k: [e.get(k), a[k]] for k in ("catawba", "english") if e.get(k) != a[k]}
                if change:
                    e.setdefault("corrections", []).append({"date": a["at"][:10], "by": "panel review", **{k: {"from": f, "to": t} for k, (f, t) in change.items()}})
                    if "catawba" in change:
                        e.setdefault("catawba_prev", e["catawba"])
                        did["spelling corrected"] += 1
                    if "english" in change:
                        did["meaning corrected"] += 1
                    e["catawba"], e["english"] = a["catawba"], a["english"]
                    if e in by_key[was] and was != now:
                        by_key[was].remove(e)
                        by_key[now].append(e)
                else:
                    did["confirmed"] += 1
            else:
                did["set aside"] += 1
            e["verification"] = {**{k: x for k, x in v.items() if k in ("page", "found_page", "method")}, "status": status,
                                 "answer": a["id"], "reviewed_at": a["at"], "was": v.get("status")}
    return did, lost


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("answers", type=Path)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    files, nowhere = collections.defaultdict(list), 0
    for a in json.loads(args.answers.read_text(encoding="utf-8"))["answers"]:
        if a.get("staging_path"):
            files[a["staging_path"]].append(a)
        else:
            nowhere += 1
    for rel, answers in sorted(files.items()):
        path = (ROOT / rel).resolve()
        if (ROOT / "woccon_language" / "catawba_staging").resolve() not in path.parents or not path.is_file():
            print(f"skipped, not a Catawba staging file here: {rel}")
            continue
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        did, lost = apply_answers(data.get("catawba_entries") or [], answers)
        print(f"{path.name}: " + (", ".join(f"{n} {k}" for k, n in did.items()) or "nothing to change"))
        for a in lost:
            print(f"   not found, left alone: {a['before']['catawba']} = {a['before']['english']}")
        if args.apply and set(did) - {"already applied"}:
            path.write_text(json.dumps(data, indent=2 if '\n  "' in raw else None, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
    if nowhere:
        print(f"{nowhere} answers belong to a source with no staging file")
    if not args.apply:
        print("Nothing was written. Add --apply to save.")


if __name__ == "__main__":
    sys.exit(main())
