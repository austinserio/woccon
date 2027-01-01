#!/usr/bin/env python3
"""Line pictures with their exact text, for training a local page reader (docs/LOCAL_READER_PLAN.md, Phase 0).

    python scripts/export_training_lines.py            # counts only
    python scripts/export_training_lines.py --write    # data/training/lines/<source>/ (git-ignored: copyrighted scans)

A line goes in only if two blind readers wrote the same text for it, neither was unsure, and the strip splits into exactly as many
lines as both readers wrote. Anything else is counted and left out, never guessed. Woccon sources (LOCKED_SHEETS) are refused.
Whole pages are held back for testing, listed in page_reread/line_split.json: a page chosen once stays there.
"""
import argparse
import collections
import concurrent.futures as cf
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from page_reread.marks import line_bands, typed_line_bands  # noqa: E402
from page_reread.notation import load_sheet  # noqa: E402
from page_reread.training import LOCKED_SHEETS, _lines  # noqa: E402

RUNS = ROOT / "data/page_reread/double_read_20261223"
SHEA = ROOT / "data/page_reread/shea1984_20261230"
# Shea was read in parts: (name, folders that together make the first reading, folders of the second).
SHEA_RUNS = [("shea1984_trial", ["pilot/reader_1"], ["pilot/reader_2"]), ("shea1984", ["full", "full2"], ["second"])]
TYPED = {"shea1984"}                        # double-spaced typescript: its own way of finding the lines
OUT = ROOT / "data/training/lines"
SPLIT = ROOT / "page_reread/line_split.json"
TEST_SHARE = 0.15


def test_pages(source, pages):
    """The same pages every time: ordered by a hash of the source and page number."""
    order = sorted(pages, key=lambda p: hashlib.sha256(f"{source}:{p}".encode()).hexdigest())
    return sorted(order[:max(1, round(len(pages) * TEST_SHARE))])


def shea_text(path, first):
    """The first readers were told to leave out the line typed under a letter; those words were read again by eye."""
    text = unicodedata.normalize("NFC", path.read_text(encoding="utf-8")).replace("\u0321", "\u0328")
    fix = json.loads((SHEA / "corrections.json").read_text(encoding="utf-8"))
    for a, b in (fix["fixes"] if first else []) + fix["marks"]:   # marks: both readers made the same mistake, settled on the print
        text = text.replace(a, b)
    return unicodedata.normalize("NFC", text)


def shea_jobs(split, write):
    jobs = []
    for name, first, second in SHEA_RUNS:
        found = [{t.stem: str(t.parents[1]) for part in parts for t in SHEA.glob(f"{part}/out/p*.txt" if "/" in part else f"{part}/reader_*/out/p*.txt")}
                 for parts in (first, second)]
        jobs += [(name, "shea1984", s, found[0][s], found[1][s], split[name], write) for s in sorted(found[0].keys() & found[1].keys())]
    return jobs


def drop_cut(lines, bands, height):
    """A line cut by the strip's edge that a reader marked [cut], guessed at or not, where the line finder kept no sliver of it.

    Look at each edge by itself: with slivers at both, dropping the wrong one pairs every line with the picture above it."""
    cut = ["[cut]" in ln for ln in lines]
    if len(lines) > len(bands) and cut[0] and bands[0][0] > 0:
        lines, cut = lines[1:], cut[1:]
    if len(lines) > len(bands) and cut[-1] and bands[-1][1] < height - 1:
        lines = lines[:-1]
    return lines


def strip_pairs(job):
    import numpy as np
    from PIL import Image
    run, sheet_id, stem, a, b, held, write = job
    sheet, page = load_sheet(sheet_id), int(stem[1:4])
    typed = sheet_id in TYPED
    x, y = [_lines(sheet, shea_text(p, first) if typed else p.read_text(encoding="utf-8"))
            for p, first in ((Path(a) / "out" / f"{stem}.txt", True), (Path(b) / "out" / f"{stem}.txt", False))]
    im = Image.open(Path(a) / "strips" / f"{stem}.png").convert("L")
    bands = (typed_line_bands if typed else line_bands)(np.asarray(im) < 128)
    if typed and bands:
        x, y = drop_cut(x, bands, im.height), drop_cut(y, bands, im.height)
    if not len(x) == len(y) == len(bands):
        return [], {"lines left out: strip doesn't split cleanly": max(len(x), len(y))}
    rows, left = [], collections.Counter()
    for i, (t, t2, (top, bottom)) in enumerate(zip(x, y, bands)):
        if t != t2:
            left["lines left out: readers differ"] += 1
        elif re.search(r"\[\?\]|\[cut\]", t) if typed else "[" in t:   # a reader's remark; Shea also prints brackets of its own
            left["lines left out: a reader was unsure"] += 1
        else:
            split = "test" if page in held else "train"
            name = f"{split}/{run}_{stem}_{i:02d}.png"
            if write:
                pad = max(4, (bottom - top) // 6)
                dest = OUT / sheet_id / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                im.crop((0, max(0, top - pad), im.width, min(im.height, bottom + pad))).save(dest)
            rows.append({"image": name, "text": t, "source": sheet_id, "run": run, "page": page, "strip": stem, "line": i, "split": split,
                         "marked": any(ord(c) > 127 for c in t), "label": "double_read_agreed"})
    return rows, left


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    runs = [(m.parent, json.loads(m.read_text())) for m in sorted(RUNS.glob("*/manifest.json"))]
    pages = collections.defaultdict(set)
    for _, m in runs:
        if m["sheet"] in LOCKED_SHEETS:
            raise SystemExit(f"{m['sheet']} is held out for grading; it is never training data")
        pages[m["sheet"]] |= set(m["pages"])
    # Part I and Part II of Siebert 1945 share a sheet and number their pages apart, so a page is run + number.
    split = json.loads(SPLIT.read_text()) if SPLIT.exists() else {d.name: test_pages(d.name, m["pages"]) for d, m in runs}
    missing = [d.name for d, _ in runs if d.name not in split]
    if missing:
        raise SystemExit(f"no test pages chosen for {missing}; add them to {SPLIT.name}")
    jobs = []
    for d, m in runs:
        where = collections.defaultdict(list)
        for r in m["readers"]:
            f = d / Path(r["folder"]).name
            for t in sorted(f.glob("out/p*.txt")):
                where[t.stem].append(str(f))
        jobs += [(d.name, m["sheet"], s, fs[0], fs[1], split[d.name], a.write) for s, fs in sorted(where.items()) if len(fs) > 1]
    if SHEA.exists():
        jobs += shea_jobs(split, a.write)
        pages["shea1984"] = set()
    rows, left = [], collections.Counter()
    with cf.ProcessPoolExecutor() as pool:
        for r, l in pool.map(strip_pairs, jobs, chunksize=8):
            rows += r
            left.update(l)
    n = collections.Counter((r["source"], r["split"]) for r in rows)
    marked = collections.Counter(r["split"] for r in rows if r["marked"])
    for s in sorted(pages):
        print(f"{s:14} train {n[s, 'train']:5}  test {n[s, 'test']:4}")
    print(f"{'all':14} train {sum(v for k, v in n.items() if k[1] == 'train'):5}  test {sum(v for k, v in n.items() if k[1] == 'test'):4}"
          f"   with phonetic marks: train {marked['train']}, test {marked['test']}")
    for k, v in left.items():
        print(f"{k}: {v}")
    if a.write:
        SPLIT.write_text(json.dumps(split, indent=1) + "\n")
        by = collections.defaultdict(list)
        for r in rows:
            by[r["source"], r["split"]].append(json.dumps(r, ensure_ascii=False))
        for (s, k), v in by.items():
            (OUT / s / f"{k}.jsonl").write_text("\n".join(v) + "\n", encoding="utf-8")
        print("written to", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
