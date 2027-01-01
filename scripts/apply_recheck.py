"""Write a recheck of doubtful Catawba words against the printed page into the entry files.

  .venv/bin/python scripts/apply_recheck.py --findings data/review/catawba_recheck_20261230/findings.json [--write]

Only ``source_image`` changes: where the word is printed, the page's spelling (``suggested``) and what the recheck found
(``recheck``). The word, its meaning and its review state stay as they were: a person decides on the review screens.

  rechecked       form (as printed), means ("yes": the page gives it this meaning; "other": it gives ``printed`` instead;
                  null: not settled), why (a line for the reviewer), also (another careful reading that differs in marks),
                  english_line (the source's English gloss line, not Catawba), page, box, rest, variants (the readers'
                  spellings, where the ones on file are cut short or of another word)
  second_reading  read_also: how a second blind reading had it, so the letters that differ can be pointed out
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.apply_word_boxes import STAGING, located  # noqa: E402


def rechecked(old, r):
    img = located(old, r["page"], r["box"], r.get("rest") or ()) if r.get("box") else dict(old or {})
    img["suggested"] = r["form"]
    if "variants" in r:
        img["variants"] = [{"form": v} for v in r["variants"]]
    img["recheck"] = {k: r[k] for k in ("means", "printed", "why", "also", "english_line") if r.get(k)}
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--findings", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    found = json.loads(Path(a.findings).read_text(encoding="utf-8"))
    key = lambda r: (r["file"], r["catawba"], r["english"])
    checks, seconds = ({key(r): r for r in found[k]} for k in ("rechecked", "second_reading"))
    used = set()
    for f in sorted(STAGING.glob("*.json")):
        raw = f.read_text(encoding="utf-8")
        data = json.loads(raw)
        for e in data.get("catawba_entries") or []:
            k = (f.name, e["catawba"], e.get("english") or "")
            # Someone who has already settled it has the last word.
            if (e.get("verification") or {}).get("status") == "reviewed" or not (k in checks or k in seconds):
                continue
            if k in checks:
                e["source_image"] = rechecked(e.get("source_image"), checks[k])
            else:
                e["source_image"] = {**(e.get("source_image") or {}), "read_also": seconds[k]["read_also"]}
            used.add(k)
        if a.write and any(k[0] == f.name for k in used):
            f.write_text(json.dumps(data, ensure_ascii=False, indent=2) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
    left = (checks.keys() | seconds.keys()) - used
    print(f"{len(used)} words updated, {len(left)} not found or already settled" + ("" if a.write else " (dry run)"))
    for k in sorted(left):
        print("  ", *k)


if __name__ == "__main__":
    main()
