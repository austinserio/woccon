#!/usr/bin/env python3
"""Prepare a full double read of a source: every page in two independent sets of reader folders.

Strips are cut per column at the best resolution the readers can take (images are kept under
2,576 px wide, the model's limit), so small marks keep the scan's real detail. Strip names are
p<page>_<n>, n counting down the first column, then the second.

  python scripts/prepare_double_read.py --pdf <pdf> --sheet matthews1967 --pages 2-19 \\
      --columns 0.08-0.51,0.47-0.92 --dpi 600 --strips 8 --pages-per-reader 5 --run-dir <dir>
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fitz  # noqa: E402

from page_reread.notation import load_sheet  # noqa: E402
from page_reread.prompt import READER_TASK, build_reader_prompt  # noqa: E402
from page_reread.strips import page_strips  # noqa: E402

MAX_PX = 2576


def parse_pages(spec: str):
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return sorted(set(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--pages", required=True)
    ap.add_argument("--columns", default="0-1", help="x ranges as fractions, e.g. 0.08-0.51,0.47-0.92")
    ap.add_argument("--dpi", type=int, default=600)
    ap.add_argument("--strips", type=int, default=8, help="strips per column")
    ap.add_argument("--overlap", type=float, default=0.03)
    ap.add_argument("--pages-per-reader", type=int, default=10)
    ap.add_argument("--run-dir", required=True)
    a = ap.parse_args()

    sheet = load_sheet(a.sheet)
    prompt = build_reader_prompt(sheet)
    doc = fitz.open(a.pdf)
    pages = parse_pages(a.pages)
    cols = [tuple(float(x) for x in c.split("-")) for c in a.columns.split(",")]
    run = Path(a.run_dir)
    if (run / "manifest.json").exists():
        raise SystemExit(f"{run} already prepared")
    # keep every strip under the readers' width limit
    w_in = max(c[1] - c[0] for c in cols) * doc[pages[0] - 1].rect.width / 72
    dpi = min(a.dpi, int(MAX_PX / w_in))
    groups = [pages[i:i + a.pages_per_reader] for i in range(0, len(pages), a.pages_per_reader)]
    readers = []
    for setno in (1, 2):  # two complete, independent reads
        for gi, group in enumerate(groups):
            k = len(readers) + 1
            folder = run / f"reader_{k}"
            (folder / "strips").mkdir(parents=True)
            (folder / "out").mkdir()
            (folder / "PROMPT.txt").write_text(prompt, encoding="utf-8")
            (folder / "TASK.txt").write_text(READER_TASK.format(folder=folder), encoding="utf-8")
            for p in group:
                n = 0
                for ci, xr in enumerate(cols):
                    for _, pix in page_strips(doc, p - 1, a.strips, dpi, a.overlap, xr):
                        pix.save(str(folder / "strips" / f"p{p:03d}_{n}.png"))
                        n += 1
            readers.append({"reader": k, "folder": str(folder.relative_to(ROOT) if folder.is_absolute() and ROOT in folder.parents else folder),
                            "pages": group, "set": setno, "double_read": setno == 2})
    manifest = {
        "pdf": a.pdf, "sheet": sheet.id, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "engine": "session_readers", "dpi": dpi, "columns": [list(c) for c in cols],
        "strips_per_column": a.strips, "strips_per_page": a.strips * len(cols), "overlap": a.overlap,
        "x_range": [cols[0][0], cols[-1][1]], "pages": pages, "double_read_pages": pages, "readers": readers,
        "note": "Full double read: readers with set 1 and set 2 cover the same pages independently.",
    }
    (run / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    w = fitz.Pixmap(str(run / "reader_1" / "strips" / f"p{pages[0]:03d}_0.png"))
    print(f"{run}: {len(pages)} pages, {len(readers)} reader folders, dpi {dpi}, strip {w.width}x{w.height}px, "
          f"{sum(len(list((run / f'reader_{r['reader']}' / 'strips').glob('*.png'))) for r in readers)} strips in all")


if __name__ == "__main__":
    main()
