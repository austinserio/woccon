#!/usr/bin/env python3
"""Report on full double reads (scripts/prepare_double_read.py): agreement, disagreements, and
answer-key sheets for a person to check.

For each run dir:
  report.json / report.md   agreement by strip, line and marked word; every disagreeing line
  key_sheet.png             ~20 marked words (spread over the sheet's mark types), each shown as
                            its printed line with both readings, numbered
  key_template.json         the same words, with an empty "printed" field for the person to fill in

  python scripts/double_read_report.py data/page_reread/double_read_20261223/*
"""
from __future__ import annotations

import collections
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fitz  # noqa: E402
import numpy as np  # noqa: E402

from page_reread.grade import grade_double_read  # noqa: E402
from page_reread.marks import line_bands, strip_ink  # noqa: E402
from page_reread.notation import load_sheet  # noqa: E402
from page_reread.readings import TOKEN, Readings  # noqa: E402

KEY_SIZE = 20
FONT_PATHS = ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
# punctuation that also appears in English text; on its own it does not make a word a key candidate
NOT_PHONETIC = {"tick", "hyphen", "en dash", "em dash", "right single quotation mark", "left single quotation mark",
                "right double quotation mark", "left double quotation mark", "apostrophe"}


def label_font(size=18):
    from PIL import ImageFont

    for f in FONT_PATHS:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def mark_types(sheet, word: str):
    """Which non-letter marks a word carries (for spreading the key over mark types)."""
    w = unicodedata.normalize("NFD", sheet.clean(word))
    kinds = set()
    for ch in w:
        if unicodedata.combining(ch):
            kinds.add(unicodedata.name(ch, "?").replace("COMBINING ", "").lower())
        elif ch in "'ʾʿ·ʔⁿᶜ-" or (ord(ch) > 127 and not ch.isalpha()):
            kinds.add({"'": "tick", "ʾ": "glottal ʾ", "ʿ": "breath ʿ", "·": "raised dot", "ʔ": "glottal ʔ",
                       "ⁿ": "superscript n", "ᶜ": "superscript c", "-": "hyphen"}.get(ch, unicodedata.name(ch, "?").lower()))
        elif ch in "əɔɪᴇʀʏχγŋč":
            kinds.add(ch)
    return kinds


def load_sets(run: Path):
    m = json.loads((run / "manifest.json").read_text())
    sets = collections.defaultdict(dict)
    for r in m["readers"]:
        folder = Path(r["folder"])
        folder = folder if folder.is_absolute() else ROOT / folder
        for f in (folder / "out").glob("p*.txt"):
            sets[r["set"]][f.stem] = (f.read_text(encoding="utf-8"), folder / "strips" / f"{f.stem}.png")
    return m, sets


def readings_from(sheet, texts):
    r = Readings(sheet)
    for stem, (t, _) in texts.items():
        r.add(int(stem[1:4]), t, strip=int(stem.split("_")[1]))
    return r


def line_crop(img_path: Path, line_idx: int, n_lines: int):
    import PIL.Image as I

    im = I.open(img_path).convert("L")
    ink = np.array(im) < 140
    bands = line_bands(ink)
    if len(bands) == n_lines and 0 <= line_idx < len(bands):
        y0, y1 = bands[line_idx]
        return im.crop((0, max(0, y0 - 12), im.width, min(im.height, y1 + 12))).convert("RGB")
    return im.convert("RGB")  # whole strip when lines can't be paired


def report(run: Path):
    m, sets = load_sets(run)
    sheet = load_sheet(m["sheet"])
    a, b = sets.get(1, {}), sets.get(2, {})
    common = sorted(set(a) & set(b))
    out = {"run": run.name, "sheet": sheet.id, "pages": len(m["pages"]), "strips_set1": len(a), "strips_set2": len(b),
           "strips_both": len(common)}
    if not common:
        (run / "report.json").write_text(json.dumps(out, indent=2))
        return out
    same_strips = same_lines = total_lines = 0
    disagreements = []
    for stem in common:
        la = [" ".join(sheet.clean(x).split()) for x in a[stem][0].splitlines() if x.strip()]
        lb = [" ".join(sheet.clean(x).split()) for x in b[stem][0].splitlines() if x.strip()]
        same_strips += la == lb
        total_lines += max(len(la), len(lb))
        for i, (x, y) in enumerate(zip(la, lb)):
            if x == y:
                same_lines += 1
            else:
                disagreements.append({"strip": stem, "line": i, "set1": x, "set2": y})
        if len(la) != len(lb):
            disagreements.append({"strip": stem, "line": None, "note": f"line counts differ: {len(la)} vs {len(lb)}"})
    ra, rb = readings_from(sheet, {k: a[k] for k in common}), readings_from(sheet, {k: b[k] for k in common})
    dr = grade_double_read(ra, rb)
    out.update({"strips_identical": f"{same_strips}/{len(common)}", "lines_identical": f"{same_lines}/{total_lines}",
                "marked_words_agree": f"{dr['agree']}/{dr['total']}", "marked_words_rate": dr["rate"],
                "disagreeing_lines": len([d for d in disagreements if d.get("line") is not None])})
    (run / "disagreements.json").write_text(json.dumps(disagreements, indent=1, ensure_ascii=False), encoding="utf-8")

    # Answer-key candidates: marked words, spread over mark types; include disputed ones on purpose.
    cands = []
    for stem in common:
        lines_a = [x for x in a[stem][0].splitlines() if x.strip()]
        lines_b = [x for x in b[stem][0].splitlines() if x.strip()]
        for li, ln in enumerate(lines_a):
            other = lines_b[li] if li < len(lines_b) else ""
            for t in TOKEN.findall(ln):
                kinds = mark_types(sheet, t)
                if not (kinds - NOT_PHONETIC) or len(sheet.letters(t)) < 3:
                    continue
                twin = next((u for u in TOKEN.findall(other) if sheet.letters(u) == sheet.letters(t)), None)
                if twin is None:  # readers may break lines differently: look in the whole strip
                    twin = next((u for u in TOKEN.findall(b[stem][0]) if sheet.letters(u) == sheet.letters(t)), None)
                cands.append({"page": int(stem[1:4]), "strip": stem, "line": li, "n_lines": len(lines_a),
                              "set1": t, "set2": twin, "agree": twin is not None and sheet.clean(twin) == sheet.clean(t),
                              "kinds": sorted(kinds)})
    random.seed(23)
    random.shuffle(cands)
    chosen, seen_kinds, seen_words = [], collections.Counter(), set()
    for want_disputed in (True, False):  # a few disputed words first: they test the readers hardest
        for c in cands:
            if len(chosen) >= KEY_SIZE or (want_disputed and (c["agree"] or len(chosen) >= KEY_SIZE // 3)):
                continue
            if c["set1"] in seen_words:
                continue
            if not want_disputed and all(seen_kinds[k] >= 3 for k in c["kinds"]):
                continue
            chosen.append(c)
            seen_words.add(c["set1"])
            for k in c["kinds"]:
                seen_kinds[k] += 1
    out["key_candidates"] = len(chosen)
    out["key_mark_types"] = dict(seen_kinds)
    tmpl = [{"n": i + 1, "page": c["page"], "strip": c["strip"], "line": c["line"], "reader_1": c["set1"],
             "reader_2": c["set2"], "marks": c["kinds"], "printed": ""} for i, c in enumerate(chosen)]
    (run / "key_template.json").write_text(json.dumps(tmpl, indent=1, ensure_ascii=False), encoding="utf-8")
    try:
        import PIL.Image as I
        import PIL.ImageDraw as D

        tiles = []
        for i, c in enumerate(chosen):
            img = line_crop(a[c["strip"]][1], c["line"], c["n_lines"])
            img.thumbnail((1400, 260))
            tiles.append((f"{i + 1}. p.{c['page']}  reader 1: {c['set1']}   reader 2: {c['set2'] or '-'}", img))
        font = label_font(20)
        W = max(t.width for _, t in tiles) + 20
        H = sum(t.height + 44 for _, t in tiles) + 20
        sheet_img = I.new("RGB", (W, H), "white")
        dr_ = D.Draw(sheet_img)
        y = 10
        for label, t in tiles:
            dr_.text((10, y), label, fill=(0, 0, 0), font=font)
            sheet_img.paste(t, (10, y + 28))
            y += t.height + 44
        sheet_img.save(run / "key_sheet.png")
    except Exception as e:  # sheet is a convenience; the template is what matters
        out["key_sheet_error"] = str(e)
    (run / "report.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    md = [f"# {run.name} ({sheet.title})", "",
          f"- pages {out['pages']}, strips read by both sets {out['strips_both']}",
          f"- strips identical {out['strips_identical']}, lines identical {out['lines_identical']}",
          f"- marked words agree {out['marked_words_agree']} ({(out['marked_words_rate'] or 0):.0%})",
          f"- disagreeing lines: {out['disagreeing_lines']} (disagreements.json)",
          f"- answer-key words to check: {len(chosen)} (key_sheet.png, key_template.json), mark types {dict(seen_kinds)}", ""]
    (run / "report.md").write_text("\n".join(md), encoding="utf-8")
    return out


if __name__ == "__main__":
    runs = [Path(p) for p in sys.argv[1:]]
    summary = [report(r) for r in runs if (r / "manifest.json").exists()]
    for s in summary:
        print(json.dumps({k: v for k, v in s.items() if k != "key_mark_types"}, ensure_ascii=False))
