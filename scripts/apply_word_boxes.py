"""Write checked word positions into the Catawba entry files, so the panel can zoom to the word.

  .venv/bin/python scripts/apply_word_boxes.py --places data/review/<name>/final.json [--write]

``final.json`` holds one row per entry: file, catawba, english, page, box ([x0, y0, x1, y1] as fractions
of the page). Only ``source_image`` changes: words, meanings and review states are left alone. The panel
picks the positions up on its next staging sync (opening the library page runs one).
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

STAGING = Path(__file__).resolve().parents[1] / "woccon_language/catawba_staging"


def located(old, page, box, rest=()):
    """``old`` with the word's box. A strip on another page no longer applies, so it is dropped."""
    img = dict(old or {})
    if img.get("page") != page or "y0" not in img:
        keep = {k: img[k] for k in ("suggested", "variants", "recheck", "read_also") if k in img}
        img = {"page": page, "strip": None, "y0": 0.0, "y1": 1.0, "x0": 0.0, "x1": 1.0, **keep}
    tidy = lambda b: [round(min(1.0, max(0.0, float(v))), 5) for v in b]
    img["word"] = tidy(box)
    img.pop("word_rest", None)
    if rest:
        img["word_rest"] = [tidy(b) for b in rest]
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--places", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    rows = collections.defaultdict(list)
    for r in json.loads(Path(a.places).read_text(encoding="utf-8")):
        assert r["box"][0] < r["box"][2] and r["box"][1] < r["box"][3], r
        rows[(r["file"], r["catawba"], r["english"])].append(r)
    total = placed = 0
    for f in sorted(STAGING.glob("*.json")):
        raw = f.read_text(encoding="utf-8")
        data = json.loads(raw)
        todo = {k: list(v) for k, v in rows.items() if k[0] == f.name}
        for e in data.get("catawba_entries") or []:
            total += 1
            got = todo.get((f.name, e["catawba"], e.get("english") or ""))
            if got:
                here = (e.get("source_image") or {}).get("page")  # the same word and meaning twice: by page, then in order
                r = next((g for g in got if g["page"] == here), got[0])
                if len(got) > 1:
                    got.remove(r)
                e["source_image"] = located(e.get("source_image"), r["page"], r["box"], r.get("rest") or ())
                placed += 1
            else:
                print("no place for", f.name, e["catawba"], e.get("english"))
        if a.write and data.get("catawba_entries"):
            f.write_text(json.dumps(data, ensure_ascii=False, indent=2) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")
    print(f"{placed} of {total} entries placed" + ("" if a.write else " (dry run)"))


if __name__ == "__main__":
    main()
