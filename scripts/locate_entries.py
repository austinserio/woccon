"""Record where each Catawba entry is printed: its PDF page and a box around the word.

  .venv/bin/python scripts/locate_entries.py --out data/review/<name>/places.json

Prints how each entry was placed. Nothing in the entry files changes here (see --help of
scripts/apply_word_boxes.py for that step), so the crops can be looked at first.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fitz  # noqa: E402

from page_reread import word_boxes as W  # noqa: E402

STAGING = ROOT / "woccon_language/catawba_staging"
D = ROOT / "data/page_reread/double_read_20261223"
RUNS = {
    "Speck-CatawbaTexts-1934": [ROOT / "data/page_reread/speck1934_2026-12-20"],
    "Gatschet-GrammaticSketch": [D / "gatschet1900"],
    "Lieber-Vocabulary": [D / "lieber1858"],
    "Matthews-CatawbaTexts": [D / "matthews1967_p02_15", D / "matthews1967_p03-14", D / "matthews1967_p16-19"],
    "Siebert-LinguisticClassificationCatawba-1945-PartI.": [D / "siebert1945_partI"],
    "Siebert-LinguisticClassificationCatawba-1945-PartII.": [D / "siebert1945_partII"],
}
CLEAN = ("Dutta", "Gallatin", "Mills", "Catawba Language_Mills")
RANK = {"matched": 3, "between": 2, "edge": 1, "no box": 0}
# printed pages that hold word lists, so a common word elsewhere in a long book isn't taken for the entry
PAGES = {"Gallatin-ArchaeologiaAmericana": range(300, 480), "Catawba Language_Mills": range(112, 122), "Mills": range(112, 122)}


def forms(e):
    img = e.get("source_image") or {}
    out = [e["catawba"]]
    if img.get("suggested"):
        out.append(img["suggested"])
    if e.get("catawba_prev"):
        out.append(e["catawba_prev"])
    return [f for f in dict.fromkeys(out) if f]


def doubtful(rec, gloss):
    """Right spelling, but the meaning isn't printed beside it: another occurrence may be the one meant."""
    return bool(rec and len(gloss) > 2 and (rec["gloss"] == 0 or rec.get("under") is False))


def real_page(name, e, known, n_pages):
    """The PDF page if one is recorded. Printed page numbers count only where the re-reading set them."""
    p = (e.get("source_image") or {}).get("page") or known.get(f"{name.replace('.pdf.json', '')}|{e['catawba']}|{e['english']}")
    return p if p and 1 <= p <= n_pages else None


def locate_file(args):
    path, pdf, picks, known, cals = args
    name = Path(path).name.replace("Catawba Language_", "")
    entries = json.loads(Path(path).read_text(encoding="utf-8")).get("catawba_entries") or []
    entries = [entries[i] for i in picks]
    doc = fitz.open(pdf)
    lines, strips, inks, cut = {}, {}, {}, {}

    def page_lines(p):
        if p not in lines:
            raw = W.page_lines(doc[p - 1])
            inks[p] = W.page_ink(doc[p - 1])
            if name.startswith(CLEAN):  # born-digital, or a text layer that already sits on the print
                lines[p] = cut[p] = raw
                return raw
            cal = cals.get(f"{Path(pdf).name}|{p}") or W.calibrate(inks[p], raw)
            cals[f"{Path(pdf).name}|{p}"] = cal
            lines[p] = W.shifted(raw, cal)
            cut[p] = W.recut(inks[p], lines[p])
        return lines[p]

    texts = {}
    for key, dirs in RUNS.items():
        if name.startswith(key):
            texts = W.runs(dirs)
    h_of = {}
    for e in entries:
        i = e.get("source_image") or {}
        if i.get("strip") is not None:
            h_of[(i["page"], i["strip"], round(i["x0"], 3), round(i["x1"], 3))] = (i["y0"], i["y1"])

    def strip_objs(k):
        if k not in strips:
            per = {}
            y = h_of.get(k)
            if y is None:  # same geometry rule the readings use
                ncol = max(kk[1] for kk in texts if kk[0] == k[0] and (kk[2], kk[3]) == (k[2], k[3])) + 1
                cols = sorted({(kk[2], kk[3]) for kk in texts if kk[0] == k[0]})
                n = ncol - (cols.index((k[2], k[3])) * (max(kk[1] for kk in texts if kk[0] == k[0]) + 1) // len(cols))
                m = k[1] % n
                y = (max(0.0, m / n - 0.03), min(1.0, (m + 1) / n + 0.03))
            page_lines(k[0])
            for t in dict.fromkeys(texts.get(k, [])):
                per[t] = W.Strip(t, [k[2], y[0], k[3], y[1]], page_lines(k[0]), inks[k[0]], name.startswith("Speck"))
            strips[k] = list(per.values())
        return strips[k]

    out = []
    for e in entries:
        img = e.get("source_image") or {}
        gloss, rec = e.get("english") or "", None
        cand = []
        if img.get("strip") is not None and texts:
            k = (img["page"], img["strip"], round(img["x0"], 3), round(img["x1"], 3))
            for s in strip_objs(k):
                for fi, f in enumerate(forms(e)):
                    r = s.find(f, img.get("line"), gloss)
                    if r:
                        cand.append((r["sim"] + 0.12 * RANK[r["how"]] - 0.05 * fi + (0.1 if r["row"] == img.get("line") else 0), r))
            if cand:
                r = max(cand, key=lambda c: c[0])[1]
                rec = {"page": img["page"], "via": "strip", **r}
                if rec["box"] and rec.get("fit") is None:
                    rec["box"] = W.snap(inks[img["page"]], rec["box"])
        long = len(e["catawba"].split()) > 4
        lost = texts and doubtful(rec, gloss)
        kept, rec = (rec, None) if lost else (None, rec)
        if texts and not (rec and rec["box"]):  # not in its recorded strip: look through the page, or every page
            at, words = real_page(name, e, known, len(doc)), []
            fs = forms(e) + ([" ".join(e["catawba"].split()[:3])] if long else [])
            for k in W.likeliest(texts, fs, gloss, [at] if at else None) + (W.likeliest(texts, fs, gloss) if lost or at else []):
                for s in strip_objs(k):
                    for fi, f in enumerate(fs):
                        r = s.find(f, None, gloss, floor=0.6)
                        if lost and r and (doubtful(r, gloss) or r["gloss"] < 0.5 or r["sim"] < min(0.9, kept["sim"])):
                            continue
                        if r and (at == k[0] or r["gloss"] >= 0.5):
                            words.append((r["score"] + 0.4 * r["gloss"] + (0.3 if r["box"] else 0) + (0.15 if at == k[0] else 0) - 0.05 * fi, k[0], r))
            if words:
                _, p, r = max(words, key=lambda c: c[0])
                rec = {"page": p, "via": "page" if at == p else "all pages", **r}
        rec = rec or kept
        # second, independent look: the text layer alone
        page = real_page(name, e, known, len(doc))
        pages = [page] if page else next((list(v) for k, v in PAGES.items() if name.startswith(k)), range(1, len(doc) + 1))
        y0, y1, x0, x1 = (img.get(k) for k in ("y0", "y1", "x0", "x1")) if img else (0, 1, 0, 1)
        hits = []
        if rec and rec["box"] and not page:
            pages = [rec["page"]]
        for p in pages:
            for f in forms(e):
                for r in W.search_lines((page_lines(p), cut[p])[1], f, gloss, floor=0.6)[:6]:
                    cx, cy = (r["box"][0] + r["box"][2]) / 2, (r["box"][1] + r["box"][3]) / 2
                    if img.get("strip") is None or (x0 <= cx <= x1 and y0 <= cy <= y1):
                        hits.append({"page": p, **r})
        hits.sort(key=lambda r: -r["score"])
        if name.startswith("Grimm"):  # a word table: English, then Catawba
            for ln in page_lines(4):
                cell = W.table_cell(inks[4], min(b[1] for b, _ in ln), max(b[3] for b, _ in ln), 1)
                if ln[0][1].lower().strip(".,") == gloss.lower().split()[0] and cell:
                    y = sorted(b[1] for b, _ in ln)[len(ln) // 2], sorted(b[3] for b, _ in ln)[len(ln) // 2]
                    hits = [{"page": 4, "score": 2, "sim": 1.0, "gloss": 1.0, "read": "row " + ln[0][1], "box": W.table_cell(inks[4], *y, 1) or cell}]
        out.append({"file": Path(path).name, "catawba": e["catawba"], "english": gloss, "excerpt": (e.get("source_excerpt") or "")[:200],
                    "status": (e.get("verification") or {}).get("status"), "printed_page": e.get("source_page"),
                    "img": {k: img.get(k) for k in ("page", "strip", "line", "suggested")} if img else None, "known": page, "rec": rec, "layer": hits[:3]})
    return out, cals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="", help="just the sources whose file name contains this")
    ap.add_argument("--again", action="store_true", help="redo just the doubtful rows of an existing --out")
    ap.add_argument("--pdfs", default=str(ROOT / "data/review/approvals_to_live_20261229/pdfs.json"))
    a = ap.parse_args()
    pdfs = json.loads(Path(a.pdfs).read_text())
    known = {f"{t}|{w}|{g}": n for t, w, g, n in json.loads((ROOT / "data/review/library_pdfs_20261229/pages.json").read_text())}
    cal_file = Path(a.out).with_name("page_shifts.json")
    cals = json.loads(cal_file.read_text()) if cal_file.is_file() else {}
    jobs = []
    for f in sorted(STAGING.glob(f"*{a.only}*.json")):
        stem = f.name.replace(".pdf.json", "").split("_")[-1] + ".pdf"
        es = json.loads(f.read_text(encoding="utf-8")).get("catawba_entries") or []
        name, n_pages = f.name.replace("Catawba Language_", "") if es else "", 10 ** 6
        page_of = collections.defaultdict(list)
        for i, e in enumerate(es):
            page_of[real_page(name, e, known, n_pages) or 0].append(i)
        loose = page_of.pop(0, [])  # no page known: these search the whole source
        groups = [loose[i:i + 8] for i in range(0, len(loose), 8)] + list(page_of.values())
        jobs += [(str(f), pdfs[stem], g, known, cals) for g in groups]
    before, where = [], []
    if a.again:
        before, at, redo = json.loads(Path(a.out).read_text(encoding="utf-8")), 0, []
        for path, pdf, g, kn, ca in jobs:
            slots = [at + n for n in range(len(g)) if doubtful(before[at + n]["rec"], before[at + n]["english"])]
            for n in range(0, len(slots), 12):
                redo.append((path, pdf, [g[x - at] for x in slots[n:n + 12]], kn, ca))
                where.append(slots[n:n + 12])
            at += len(g)
        assert at == len(before), "the entry files changed since --out was written"
        jobs = redo
    with ProcessPoolExecutor(6) as ex:
        rows = []
        for n, (part, found) in enumerate(ex.map(locate_file, jobs, chunksize=1)):
            if a.again:
                for x, r in zip(where[n], part):
                    assert (before[x]["catawba"], before[x]["english"]) == (r["catawba"], r["english"])
                    before[x] = r
            rows += part
            cals.update(found)
    if a.again:
        rows = before
    cal_file.write_text(json.dumps(cals))
    Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")

    def agree(r):
        b, l = (r["rec"] or {}).get("box"), r["layer"][0]["box"] if r["layer"] else None
        if not b or not l:
            return "no second look"
        return "agree" if min(b[2], l[2]) > max(b[0], l[0]) and min(b[3], l[3]) > max(b[1], l[1]) else "differ"

    c = collections.Counter()
    for r in rows:
        kind = r["rec"]["how"] + (" exact" if r["rec"]["sim"] >= 0.95 else " close") if r["rec"] else ("layer" if r["layer"] else "nothing")
        c[(r["file"][17:40], kind, agree(r) if r["rec"] else "")] += 1
    for k, n in sorted(c.items()):
        print(n, *k)


if __name__ == "__main__":
    main()
