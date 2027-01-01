"""Compare two independent readings of handwritten notes, page by page.

    python -m page_reread.compare_notes data/page_reread/<run>        # writes <run>/compare/<page>.txt and summary.json

A run folder holds setNN_reader1 and setNN_reader2, each with out/<page>_<strip>.txt. Strips overlap, and lines cut at a strip's
edge are marked [cut] by the readers, so a word is compared over the whole page and cut lines don't count. Dashes are treated alike.
Only words with a letter or mark English doesn't use are compared: those are the ones that can't be checked by sense.
"""
from __future__ import annotations

import collections
import json
import re
import sys
import unicodedata as u
from pathlib import Path

MARKED = re.compile(r"[ʔ·ąęįǫųəɔʌɛɩʊʋıčšžθðŋɣχʰʷáéíóúýàèìòùāēīōūăĕĭŏŭ\u0328\u0301\u0300\u0304\u0306\u030c]")
bare = lambda s: re.sub(r"[^a-z]", "", u.normalize("NFD", s).lower().replace("ı", "i"))


def words(folder, page):
    out = collections.Counter()
    for p in sorted(Path(folder, "out").glob(page + "_*.txt")):
        here = set()
        for line in u.normalize("NFC", p.read_text(encoding="utf-8")).splitlines():
            if "[cut]" in line:
                continue
            line = re.sub(r"[–—]", "-", re.sub(r"\[(added|struck:?)\]?", " ", line))
            here |= {t.strip("-.") for t in re.findall(r"[^\s,;()\[\]{}“”\"‘’'=:]+", line) if MARKED.search(t)}
        for t in here:
            out[t] += 1
    return out


def compare(run):
    run, rows = Path(run), []
    (run / "compare").mkdir(exist_ok=True)
    for one in sorted(run.glob("set*_reader1")):
        two = one.with_name(one.name[:-1] + "2")
        for page in sorted({p.stem.rsplit("_", 1)[0] for p in (one / "out").glob("*.txt")}):
            a, b = set(words(one, page)), set(words(two, page))
            left, right, pairs = sorted(a - b), sorted(b - a), []
            for x in list(left):
                y = next((y for y in right if bare(y) == bare(x)), None)
                if y:
                    pairs.append((x, y)); left.remove(x); right.remove(y)
            rows.append({"set": one.name[:5], "page": page, "agree": len(a & b), "differ": pairs, "only1": left, "only2": right})
            text = [f"{page}: {len(a & b)} marked words agree"] + [f"  differ: 1 {x}   2 {y}" for x, y in pairs] + [f"  only reader 1: {x}" for x in left] + [f"  only reader 2: {x}" for x in right]
            (run / "compare" / f"{page}.txt").write_text("\n".join(text) + "\n", encoding="utf-8")
    (run / "compare/summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return rows


if __name__ == "__main__":
    by = collections.defaultdict(lambda: [0, 0, 0, 0])
    for r in compare(sys.argv[1]):
        for i, v in enumerate((1, r["agree"], len(r["differ"]), len(r["only1"]) + len(r["only2"]))):
            by[r["set"]][i] += v; by["all"][i] += v
    for k, (n, a, d, o) in by.items():
        print(f"{k}: {n} pages, {a} agree, {d} differ in a mark or letter shape, {o} in one reading only")
