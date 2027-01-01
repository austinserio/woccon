#!/usr/bin/env python3
"""Apply checked corrections to a double-read run without losing what the readers wrote.

Each run folder may hold corrections.json: [{"strip", "set", "line", "from", "to", "source"}], where
`line` counts non-blank lines in that strip (null = every line) and `source` says who checked it.
The first run copies every reader's out/ to out_raw/. out/ is then rebuilt from out_raw/ each time, so
running it again changes nothing. Grade readers on out_raw/; train and match from out/.

  python scripts/apply_reading_corrections.py data/page_reread/double_read_20261223/*
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"\s,.;:!?\"“”()\[\]⟨⟩<>"  # the characters that end a word in page_reread.readings.TOKEN


def replace_word(line: str, old: str, new: str):
    return re.subn(rf"(?<![^{EDGE}]){re.escape(old)}(?![^{EDGE}])", lambda _: new, line)


def correct(text: str, fixes) -> tuple[str, list]:
    """(new text, fixes that matched nothing). Fixes must say which printed line they are for, or None."""
    lines, missed = text.split("\n"), []
    filled = [i for i, ln in enumerate(lines) if ln.strip()]
    for f in fixes:
        where = filled if f["line"] is None else filled[f["line"]:f["line"] + 1]
        hits = 0
        for i in where:
            lines[i], n = replace_word(lines[i], f["from"], f["to"])
            hits += n
        if not hits:
            missed.append(f)
    return "\n".join(lines), missed


def apply_run(run: Path) -> dict:
    fixes = json.loads((run / "corrections.json").read_text(encoding="utf-8"))
    manifest = json.loads((run / "manifest.json").read_text())
    done, missed, files = 0, [], 0
    seen = set()
    for r in manifest["readers"]:
        folder = Path(r["folder"])
        folder = folder if folder.is_absolute() else ROOT / folder
        raw = folder / "out_raw"
        if not raw.exists():
            shutil.copytree(folder / "out", raw)
        for f in sorted(raw.glob("p*.txt")):
            mine = [x for x in fixes if x["set"] == r["set"] and x["strip"] == f.stem]
            seen.update((x["set"], x["strip"]) for x in mine)
            text = f.read_text(encoding="utf-8")
            new, bad = correct(text, mine)
            (folder / "out" / f.name).write_text(new, encoding="utf-8")
            files += new != text
            done += len(mine) - len(bad)
            missed += bad
    missed += [x for x in fixes if (x["set"], x["strip"]) not in seen]
    return {"run": run.name, "applied": done, "files_changed": files, "missed": missed}


if __name__ == "__main__":
    results = [apply_run(Path(p)) for p in sys.argv[1:] if (Path(p) / "corrections.json").exists()]
    for res in results:
        print(json.dumps(res, ensure_ascii=False))
    sys.exit(1 if any(r["missed"] for r in results) else 0)
