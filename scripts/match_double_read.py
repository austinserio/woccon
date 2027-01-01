#!/usr/bin/env python3
"""Match staged Catawba entries to a source that two readers transcribed in full.

    python scripts/match_double_read.py --source gatschet1900 [--source ...]     # writes matches, changes nothing
    python scripts/match_double_read.py --source gatschet1900 --apply            # staging + local panel DB, with a backup

An entry is settled when its letters (or, if the gloss is printed beside it, nearly its letters) are
on the page and BOTH readers wrote that word the same way. Otherwise it goes to review with the
spellings found. Forms are copied from the readings, never retyped.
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

from page_reread.notation import load_sheet  # noqa: E402
from page_reread.readings import TOKEN  # noqa: E402

RUNS = ROOT / "data/page_reread/double_read_20261223"
STAGE = ROOT / "woccon_language/catawba_staging"
S = "Catawba Language_"
SOURCES = {  # runs, staging file, what to subtract from a printed page number to get the PDF page
    "gatschet1900": (["gatschet1900"], S + "Gatschet-GrammaticSketchOfTheCatawbaLanguage-1900.pdf.json", 525),
    "lieber1858": (["lieber1858"], S + "Lieber-VocabularyOfTheCatawbaLanguage-1858.pdf.json", None),
    "matthews1967": (["matthews1967_p02_15", "matthews1967_p03-14", "matthews1967_p16-19"], S + "Matthews-CatawbaTexts-1967.pdf.json", None),
    "siebert1945_partI": (["siebert1945_partI"], S + "Siebert-LinguisticClassificationCatawba-1945-PartI.pdf.json", None),
    "siebert1945_partII": (["siebert1945_partII"], S + "Siebert-LinguisticClassificationCatawba-1945-PartII.pdf.json", None),
}
STOP = set("the a an of to is it in on or and i he she they you we him her his my me be for with that this".split())


@functools.lru_cache(maxsize=None)
def words(s):
    w = re.findall(r"[a-z]{2,}", re.sub(r"\([^)]*\)|\[[^]]*\]", " ", (s or "").lower()))
    return frozenset(x for x in w if x not in STOP) or frozenset(w)


def near(gloss, text):
    """Share of the gloss's words printed in `text`."""
    g = words(gloss)
    return len(g & words(text)) / len(g) if g else 0.0


def load(source, sheet):
    """{reader set: [occurrence]}, one per word, with the text printed around it."""
    out = {1: [], 2: []}
    for run in SOURCES[source][0]:
        m = json.loads((RUNS / run / "manifest.json").read_text())
        for r in m["readers"]:
            for f in sorted((RUNS / run / f"reader_{r['reader']}" / "out").glob("p*.txt")):
                page, strip = int(f.stem[1:4]), int(f.stem.split("_")[1])
                lines = f.read_text(encoding="utf-8").splitlines()
                rows, cols = m["strips_per_column"], m["columns"]
                col, row = strip // rows, strip % rows
                for i, ln in enumerate(lines):
                    toks = []
                    for t in TOKEN.findall(ln.replace("[cut]", "").replace("[?]", "?")):
                        t = sheet.clean(t).lstrip("‘“").rstrip("’”") if "‘" in ln else sheet.clean(t).lstrip("“").rstrip("”")
                        t = re.sub(r"\^\d+$", "", t).lstrip("—")  # footnote number; dash before an entry
                        if sheet.letters(t):
                            toks.append(t)
                    here = " ".join(lines[max(0, i - 1): i + 2])
                    img = {"page": page, "strip": strip, "line": i, "y0": round(max(0, row / rows - m["overlap"]), 4),
                           "y1": round(min(1, (row + 1) / rows + m["overlap"]), 4), "x0": cols[col][0], "x1": cols[col][1]}
                    out[2 if r["double_read"] else 1].append({"toks": toks, "L": [sheet.letters(t) for t in toks], "line": ln, "near": here, "img": img})
    return out


def index(lines, sizes):
    idx = {n: collections.defaultdict(list) for n in sizes}
    for ln in lines:
        for n in sizes:
            for i in range(len(ln["toks"]) - n + 1):
                idx[n]["".join(ln["L"][i:i + n])].append({"form": " ".join(ln["toks"][i:i + n]), "line": ln["line"], "near": ln["near"], "img": ln["img"]})
    return idx


def match(source):
    sheet = load_sheet(re.sub(r"_part.*", "", source))
    _, name, offset = SOURCES[source]
    entries = json.loads((STAGE / name).read_text(encoding="utf-8"))["catawba_entries"]
    sizes = {max(1, len((e.get("catawba") or "").split())) for e in entries}
    lines = load(source, sheet)
    idx = {k: index(v, sizes) for k, v in lines.items()}
    keys = {n: sorted(set(idx[1][n]) & set(idx[2][n])) for n in sizes}
    out = []
    for i, e in enumerate(entries):
        form, eng = e.get("catawba") or "", e.get("english") or ""
        L, n = sheet.letters(form), max(1, len(form.split()))
        try:
            page = int(str(e.get("source_page")).split("-")[0]) - offset if offset else None
        except ValueError:
            page = None

        def best(k):
            """The occurrences most likely to be this entry, by gloss, then cited page."""
            occ = [(near(eng, o["line"]) + near(eng, o["near"]) + (0.4 if page == o["img"]["page"] else 0), o) for k_ in [k] for s in (1, 2) for o in ({**x, "set": s} for x in idx[s][n].get(k_, []))]
            top = max((s for s, _ in occ), default=0)
            return top, [o for s, o in occ if s >= top - 1e-9]

        slips, how, score, occ = 0, "not_found", 0, []
        if L and (idx[1][n].get(L) or idx[2][n].get(L)):
            how, (score, occ) = "same letters", best(L)
        elif len(L) >= 3:
            c = [(r, *best(k)) for k in keys[n] if abs(len(k) - len(L)) <= 3 for r in [difflib.SequenceMatcher(None, L, k).ratio()] if r >= 0.75]
            c = [x for x in c if x[1] >= 1.0] or sorted(c, key=lambda x: -x[0])[:1]
            if c:
                r, score, occ = max(c, key=lambda x: (x[1] >= 1.0, x[0]))
                how = "near letters + gloss" if score >= 1.0 and r >= 0.8 else "close"
        sets = {s: collections.Counter(o["form"] for o in occ if o["set"] == s) for s in (1, 2)}
        forms = sets[1] + sets[2]
        if how == "near letters + gloss":
            # only a small misreading of the same word counts; a missing piece or an English word doesn't
            P = sheet.letters(forms.most_common(1)[0][0])
            ops = [o for o in difflib.SequenceMatcher(None, L, P, autojunk=False).get_opcodes() if o[0] != "equal"]
            edits = sum(max(b - a_, d - c_) for _, a_, b, c_, d in ops)
            if abs(len(P) - len(L)) > 1 or edits > max(1, len(L) // 4) or P[:1] + P[-1:] != L[:1] + L[-1:] and edits > 1 \
                    or words(forms.most_common(1)[0][0]) & words(eng) or (len(L) <= 4 and forms.most_common(1)[0][0].isascii()):
                how = "close"
            slips = edits
        both = set(sets[1]) & set(sets[2])
        # a short word with no gloss beside it could be some other word
        agreed = len(both) == 1 and len(forms) == 1 and (score >= 0.5 or len(L) >= 5)
        prop = forms.most_common(1)[0][0] if forms else None
        if prop and prop.endswith("-") and not form.rstrip("] ").endswith("-") and not source.startswith("siebert"):
            how = "close"  # cut at a line break: only part of the word
        if how == "not_found":
            status = "not_found"
        elif how == "close":
            status = "fuzzy"
        else:
            base = "unchanged" if sheet.clean(form) == prop else "apostrophe_style" if sheet.same_apart_from_apostrophe_style(form, prop) \
                else "marks_differ" if how == "same letters" else "letters_differ"
            # Matthews' stored meanings are often wrong, and some "words" are his English word-for-word
            # lines (he-see-re), so there the English must be printed beside the word too
            unsure = source == "matthews1967" and (score < 0.5 or words(form) & words(eng))
            status = base if agreed and not unsure else base + "+variants"
        img = next((o["img"] for o in occ if o["form"] == prop), None)
        var = sorted(forms) if len(forms) > 1 else ([prop] if "+variants" in status else [])
        out.append({"index": i, "stored": form, "english": e.get("english"), "cited_page": e.get("source_page"), "status": status, "how": how, "slips": slips,
                    "gloss_beside": round(score, 2), "proposed": prop, "found_page": img and img["page"], "variants_on_page": var, "source_image": img,
                    "variant_images": {v: next(o["img"] for o in occ if o["form"] == v) for v in var}})
    # two entries with different meanings can't both be the same printed word by way of a loose match
    for r in out:
        if r["slips"] >= 2 and any(o["proposed"] == r["proposed"] and o["slips"] < r["slips"] and o["english"] != r["english"]
                                   and o["status"] not in ("fuzzy", "not_found") for o in out):
            r["status"], r["variants_on_page"] = "fuzzy", []
    return STAGE / name, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", action="append", choices=list(SOURCES), required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="go through the apply step without saving")
    a = ap.parse_args()
    for source in a.source:
        staging, rows = match(source)
        (RUNS / f"matches_{source}.json").write_text(json.dumps({"staging": str(staging), "matches": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(source, len(rows), dict(collections.Counter(r["status"] for r in rows).most_common()))
        if a.apply or a.dry_run:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")
            from page_reread.apply import apply_matches, check_staging_panel_agree
            from panel_api.db import get_session_factory
            session = get_session_factory()()
            print("  applied", apply_matches(staging, rows, "opus_double_read_2026-12-23", session=session, backup_dir=ROOT / "data/backups/catawba_staging",
                                             dry_run=not a.apply))
            if a.apply:
                print("  check", check_staging_panel_agree(staging, session))


if __name__ == "__main__":
    main()
