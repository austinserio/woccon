#!/usr/bin/env python3
"""Sort the uncertain Speck 1934 entries by finding the printing each one came from.

Speck prints an English gloss under every Catawba word. The first matching pass looked only at the
letters, so an entry whose word is printed several ways was left "variant_review", and one whose
letters had been garbled was left "close match" or "not found". Here each entry is matched on its
letters AND its gloss.

Writes <out>/resolved.json, one row per uncertain entry:
  settled   one spelling is printed over this gloss (form copied from the reading)
  spellings the word is printed over this gloss with different marks -> a person looks
  letters   the gloss matches but the letters differ from what we stored -> a person looks
  no_match  nothing on the page fits both
Changes nothing else.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import functools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from page_reread.marks import is_english_line  # noqa: E402
from page_reread.notation import load_sheet  # noqa: E402

STAGING = ROOT / "woccon_language/catawba_staging/Catawba Language_Speck-CatawbaTexts-1934.pdf.json"
SESSION = ROOT / "data/page_reread/speck1934_2026-12-20"
WORD = re.compile(r"[^\s,.;:!?\"“”()\[\]⟨⟩<>]+")
STOP = {"the", "a", "an", "it", "is", "of", "to", "be", "was", "and"}
# letters the old extraction confused; used to compare, never to write a form
CONFUSED = [("æ", "ə"), ("ɛ", "ə"), ("ɔ", "o"), ("ǝ", "ə"), ("q", "o"), ("ą", "a"), ("ǫ", "o"), ("ę", "e"), ("į", "i"), ("ų", "u")]


@functools.lru_cache(maxsize=None)
def gloss_words(s):
    w = re.findall(r"[a-z]+", re.sub(r"\[.*?\]|\(.*?\)", " ", (s or "").lower())) or re.findall(r"[a-z]+", (s or "").lower())
    return [x for x in w if x not in STOP] or w


@functools.lru_cache(maxsize=None)
def gloss_score(a, b):
    a, b = set(gloss_words(a)), set(gloss_words(b))
    if not a or not b:
        return 0.0
    hit = sum(1 for x in a if any(x == y or (min(len(x), len(y)) > 3 and (x.startswith(y[:4]) and y.startswith(x[:4]))) for y in b))
    return hit / max(len(a), len(b))


def loose(sheet, s):
    s = sheet.letters(s)
    for a, b in CONFUSED:
        s = s.replace(a, b)
    return s


def interlinear(sheet):
    """Every (Catawba word, printed gloss, page, strip, line) in the first readers' transcriptions."""
    m = json.loads((SESSION / "manifest.json").read_text())
    out = []
    for r in m["readers"]:
        if r["double_read"]:
            continue
        for f in sorted((ROOT / r["folder"] / "out").glob("p*.txt")):
            page, strip = int(f.stem[1:4]), int(f.stem[5:])
            lines = f.read_text(encoding="utf-8").splitlines()
            for i, ln in enumerate(lines):
                if not ln.strip() or is_english_line(ln):
                    continue
                gl = next((lines[j] for j in range(i + 1, min(i + 3, len(lines))) if lines[j].strip()), "")
                if not gl or not is_english_line(gl):
                    gl = ""
                toks = [(t.start(), t.group()) for t in WORD.finditer(ln.replace("[cut]", "     ")) if sheet.letters(t.group())]
                # a gloss chunk (2+ spaces apart) belongs to the word whose start is nearest
                chunks = [(c.start(), c.group()) for c in re.finditer(r"\S+(?: \S+)*", gl)]
                gloss = collections.defaultdict(list)
                if toks:
                    if len(chunks) == len(toks):
                        for (k, _), (_, c) in zip(toks, chunks):
                            gloss[k].append(c)
                    else:
                        for s, c in chunks:
                            gloss[min(toks, key=lambda t: abs(t[0] - s))[0]].append(c)
                for n, (k, t) in enumerate(toks):
                    out.append({"form": sheet.clean(t).replace("''", "'ʾ"), "raw": t, "gloss": " ".join(gloss[k]), "page": page,
                                "strip": strip, "line": i, "n": n, "of": len(toks), "text": ln})
    return out


def join_adjacent(occ, n):
    """Phrases of n words on one line."""
    for i in range(len(occ) - n + 1):
        g = occ[i:i + n]
        if all((x["page"], x["strip"], x["line"]) == (g[0]["page"], g[0]["strip"], g[0]["line"]) for x in g):
            yield {**g[0], "form": " ".join(x["form"] for x in g), "raw": " ".join(x["raw"] for x in g), "gloss": " ".join(x["gloss"] for x in g)}


def resolve(entries, sheet):
    occ = interlinear(sheet)
    by_n = {1: occ, 2: list(join_adjacent(occ, 2)), 3: list(join_adjacent(occ, 3))}
    for v in by_n.values():
        for o in v:
            o["L"], o["Z"] = sheet.letters(o["form"]), loose(sheet, o["form"])
    rows = []
    for i, e in enumerate(entries):
        status = (e.get("verification") or {}).get("status")
        if status == "verified":
            continue
        form, eng = e.get("catawba") or "", e.get("english") or ""
        n = len(form.split())
        L, Z = sheet.letters(form), loose(sheet, form)
        cited = str(e.get("source_page") or "").split("-")[0]
        cand = []
        for o in by_n.get(n, []):
            g = gloss_score(eng, o["gloss"])
            if g < 0.5:
                continue
            f = 1.0 if o["L"] == L else 0.97 if o["Z"] == Z else difflib.SequenceMatcher(None, Z, o["Z"]).ratio()
            if f >= 0.7:
                cand.append((f, g, o))
        row = {"index": i, "stored": form, "english": eng, "was": status}
        if cand:
            top = max(c[0] for c in cand)
            best = [c for c in cand if c[0] >= top - 1e-9]
            if cited.isdigit():
                best = [c for c in best if c[2]["page"] == int(cited)] or best
            gm = max(c[1] for c in best)
            best = [c for c in best if c[1] >= gm - 1e-9]
            forms = collections.Counter(c[2]["form"] for c in best)
            row.update(match=round(top, 3), gloss_match=round(gm, 2), forms=dict(forms),
                       places=[{k: c[2][k] for k in ("form", "raw", "gloss", "page", "strip", "line", "n", "of")} for c in best])
            row["group"] = ("spellings" if len(forms) > 1 else "settled") if top >= 0.97 else "letters"
        else:
            row["group"] = "no_match"
        rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--staging", default=str(STAGING))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    entries = json.loads(Path(a.staging).read_text(encoding="utf-8"))["catawba_entries"]
    rows = resolve(entries, load_sheet("speck1934"))
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / "resolved.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(collections.Counter(r["group"] for r in rows))
    print(collections.Counter((r["was"], r["group"]) for r in rows))


if __name__ == "__main__":
    main()
