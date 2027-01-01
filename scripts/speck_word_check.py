#!/usr/bin/env python3
"""Second, blind reading of the Speck 1934 words that are still uncertain.

  group    resolved.json -> words.json: one row per distinct word, with the entries it settles and
           the printed places to look at
  crops    words.json -> crops/ and reader folders of numbered word crops (no spellings shown)

A word is settled without a second reading only if the first readers wrote it the same way in at
least two places and that spelling is twice as common as any other. Changes no word list.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import json
import random
import re
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from page_reread.marks import is_english_line, line_bands, line_marks, strip_ink, text_marks  # noqa: E402
from page_reread.notation import load_sheet  # noqa: E402
from page_reread.prompt import build_reader_prompt  # noqa: E402
from page_reread.review_page import segment_words, trim_punctuation  # noqa: E402
from page_reread.strips import page_strips  # noqa: E402
from scripts.speck_resolve_by_gloss import SESSION, STAGING, gloss_score, interlinear, join_adjacent, loose  # noqa: E402

SCALE = 2  # crops are cut from strips rendered at twice the reading dpi
FOOTNOTE = re.compile(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+$|(?<=\D)\d$")


def tidy(form):
    return " ".join(FOOTNOTE.sub("", w) for w in form.split())


def group(entries, sheet):
    occ = interlinear(sheet)
    by_n = {1: occ, 2: list(join_adjacent(occ, 2)), 3: list(join_adjacent(occ, 3))}
    for v in by_n.values():
        for o in v:
            o["form"] = tidy(o["form"])
            o["L"], o["Z"] = sheet.letters(o["form"]), loose(sheet, o["form"])
    words, left = {}, []
    for i, e in enumerate(entries):
        if (e.get("verification") or {}).get("status") == "verified":
            continue
        form, eng = e.get("catawba") or "", e.get("english") or ""
        L, Z, pool = sheet.letters(form), loose(sheet, form), by_n.get(len(form.split()), [])
        cited = str(e.get("source_page") or "").split("-")[0]
        cand = []
        for o in pool:
            g = gloss_score(eng, o["gloss"])
            if g < 0.5:
                continue
            f = 1.0 if o["L"] == L else 0.99 if o["Z"] == Z else difflib.SequenceMatcher(None, Z, o["Z"]).ratio()
            if (g >= 0.99 and f >= 0.8) or (g >= 0.5 and f >= 0.9):
                cand.append((f, g, o))
        how = "gloss"
        if not cand and len(L) >= 3:  # same letters printed over some other gloss
            cand = [(1.0, 0.0, o) for o in pool if o["L"] == L]
            how = "letters only"
        if not cand:
            left.append(i)
            continue
        cand.sort(key=lambda c: (c[0] + c[1] / 2, str(c[2]["page"]) == cited), reverse=True)
        o = cand[0][2]
        w = words.setdefault((o["Z"], how), {"entries": [], "how": how, "gloss": o["gloss"], "seen": {}})
        w["entries"].append(i)
        for f, g, c in cand:
            if c["Z"] == o["Z"]:
                w["seen"][(c["page"], c["strip"], c["line"], c["n"])] = c
    rows = []
    for k, w in enumerate(words.values()):
        places = sorted(w.pop("seen").values(), key=lambda c: (c["page"], c["strip"], c["line"]))
        forms = collections.Counter(p["form"] for p in places).most_common()
        w["id"] = f"w{k:03d}"
        w["forms"] = dict(forms)
        w["settled"] = forms[0][1] >= 2 and (len(forms) == 1 or forms[0][1] >= 2 * forms[1][1])
        # one place for each of the (up to 3) commonest spellings, away from the page edge if possible
        w["look"] = []
        for f, _ in forms[:3]:
            ps = [p for p in places if p["form"] == f]
            p = min(ps, key=lambda p: ("[cut]" in p["text"], p["n"] == p["of"] - 1))
            w["look"].append({x: p[x] for x in ("form", "raw", "gloss", "page", "strip", "line", "n", "of", "text")})
        rows.append(w)
    return rows, left


def pair_lines(ink, text):
    """{index in text.splitlines(): (y0, y1)}: best in-order pairing of ink bands with transcribed lines,
    by how much ink each line should have and how many words apart it falls. Either side may skip."""
    lines = [(i, ln) for i, ln in enumerate(text.splitlines()) if ln.strip()]
    bands = [b for b in line_bands(ink) if b[1] - b[0] >= 12]
    if not lines or not bands:
        return {}
    # ink columns and wide gaps per band; letters and words per line
    cols = [ink[a:b].any(0) for a, b in bands]
    inked = np.array([c.sum() for c in cols], float)
    chars = np.array([len(re.sub(r"\[(cut|\?)\]|\s", "", ln)) or 1 for _, ln in lines], float)
    per = np.median(np.sort(inked)[::-1][: len(lines)]) / np.median(chars)
    def gaps(c):
        x = np.flatnonzero(c)
        return int((np.diff(x) > 26).sum()) if len(x) else 0
    g = [gaps(c) for c in cols]
    w = [len(re.findall(r"\s{2,}", re.sub(r"\[(cut|\?)\]", "", ln).strip())) for _, ln in lines]
    raised = [len(line_marks(ink[a:b])[0]) for a, b in bands]
    want = [0 if is_english_line(ln) else len(text_marks(ln)) for _, ln in lines]
    n, m, skip = len(bands), len(lines), 1.2
    D = np.full((n + 1, m + 1), 1e9)
    D[0] = np.arange(m + 1) * skip
    D[:, 0] = np.arange(n + 1) * skip
    B = {}
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c = 2 * abs(np.log(max(inked[i - 1], 1) / (per * chars[j - 1]))) + 0.15 * abs(g[i - 1] - w[j - 1]) \
                + 0.25 * min(4, abs(raised[i - 1] - want[j - 1]))
            opts = (D[i - 1, j - 1] + c, D[i - 1, j] + skip, D[i, j - 1] + skip)
            k = int(np.argmin(opts))
            D[i, j], B[i, j] = opts[k], k
    out, i, j = {}, n, m
    while i and j:
        k = B[i, j]
        if k == 0:
            out[lines[j - 1][0]] = bands[i - 1]
        i, j = i - (k != 2), j - (k != 1)
    return out


def locate(ink, look, text):
    """(box, width per letter) of the word(s) `look` on its strip, or None if lines or words don't pair up."""
    idx = pair_lines(ink, text)
    if look["line"] not in idx:
        return None
    y0, y1 = idx[look["line"]]
    toks = re.sub(r"\[(cut|\?)\]|\|", " ", text.splitlines()[look["line"]]).split()
    want = look["raw"].split()
    bare = lambda t: t.strip(".,;:!()[]“”\"")
    hits = [i for i in range(len(toks) - len(want) + 1) if all(bare(want[j]) in toks[i + j] for j in range(len(want)))]
    words = segment_words(ink[y0:y1], len(toks))
    if not hits or words is None:
        return None
    i = min(hits, key=lambda h: abs(h - look["n"]))
    x0, x1 = words[i][0], words[i + len(want) - 1][1]
    if len(want) == 1:
        x0, x1 = trim_punctuation(ink[y0:y1], x0, x1, toks[i])
    return [int(v) for v in (x0, y0, x1, y1)], (x1 - x0) / max(1, len(re.sub(r"\W", "", "".join(want))))


def cut_page(job):
    """Find every word wanted from one page, and save the page at SCALE x dpi to cut them from."""
    import fitz

    pdf, dpi, page, looks, out = job
    doc, done, inks = fitz.open(pdf), [], {}
    small = dict(page_strips(doc, page - 1, 6, dpi))
    path = out / "pages" / f"p{page:03d}.png"
    if not path.exists():
        z = dpi * SCALE / 72
        doc[page - 1].get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY, alpha=False).save(str(path))
    page_h = doc[page - 1].rect.height * dpi / 72
    for lk in looks:
        n = lk["strip"]
        if n not in inks:
            inks[n] = strip_ink(small[n])
        got = locate(inks[n], lk, Path(lk["file"]).read_text(encoding="utf-8"))
        box = None
        if got:
            x0, y0, x1, y1 = got[0]
            y0 -= 12  # line bands can leave out i-dots and high ticks
            if y1 > inks[n].shape[0] - 14:  # cut by the strip's edge, not the page's
                y1 = y0 + 74
            top = max(0.0, n / 6 - 0.03) * page_h
            box = [int(v * SCALE) for v in (x0, y0 + top, x1, y1 + top)]
        done.append({**lk, "image": str(path), "box": box, "per": got and round(got[1], 1)})
    return done


# crops seen by eye to be on the wrong word
WRONG_CROP = {"w013a", "w139b", "w140a", "w277a", "w288a", "w304b", "w373a", "w398a"}


def crops(out, workers=6, per_sheet=10, readers=3, settled=False):
    rd, cj = ("readers_settled", "crops_settled.json") if settled else ("readers", "crops.json")
    m = json.loads((SESSION / "manifest.json").read_text())
    folder = {p: ROOT / r["folder"] / "out" for r in m["readers"] if not r["double_read"] for p in r["pages"]}
    words = json.loads((out / "words.json").read_text())["words"]
    (out / "pages").mkdir(exist_ok=True)
    jobs = collections.defaultdict(list)
    for w in words:
        for j, lk in enumerate(w["look"] if w["settled"] == settled else []):
            jobs[lk["page"]].append({**lk, "id": f"{w['id']}{'abc'[j]}", "file": str(folder[lk["page"]] / f"p{lk['page']:03d}_{lk['strip']}.txt")})
    with ProcessPoolExecutor(workers) as ex:
        got = [x for r in ex.map(cut_page, [(m["pdf"], m["dpi"], p, v, out) for p, v in jobs.items()]) for x in r]
    good = [g for g in got if g["box"] and g["id"] not in WRONG_CROP]
    random.Random(7).shuffle(good)  # so two printings of one word don't sit together
    font, key = None, {}
    from scripts.double_read_report import label_font
    font = label_font(34)
    sheets = [good[i:i + per_sheet] for i in range(0, len(good), per_sheet)]
    for s, items in enumerate(sheets):
        r = out / rd / f"reader_{s % readers + 1}"
        (r / "strips").mkdir(parents=True, exist_ok=True)
        (r / "out").mkdir(exist_ok=True)
        rows = []
        for it in items:
            im = Image.open(it["image"]).convert("RGB")
            x0, y0, x1, y1 = it["box"]
            rows.append(im.crop((max(0, x0 - 24), max(0, y0 - 16), min(im.width, x1 + 24), min(im.height, y1 + 16))))
        W, H = 130 + max(r_.width for r_ in rows), sum(r_.height + 34 for r_ in rows)
        sheet, y = Image.new("RGB", (W, H), "white"), 10
        for n, (it, c) in enumerate(zip(items, rows), 1):
            ImageDraw.Draw(sheet).text((10, y + c.height // 2 - 20), f"{n}:", font=font, fill=(0, 0, 200))
            sheet.paste(c, (110, y))
            y += c.height + 34
            key[f"{s:02d}:{n}"] = it["id"]
        sheet.save(r / "strips" / f"s{s:02d}.png")
    sh = load_sheet("speck1934")
    prompt = ("Each image holds up to 10 numbered crops. Each crop is one Catawba word (sometimes two or three) cut from "
              "a page of a 1934 book.\nTranscribe each crop exactly as printed, one per line, as `number: word`. Never correct, "
              "normalize or complete a word, and don't make one crop agree with another: the book itself varies.\n\n"
              "Reproduce every mark. Use exactly these characters:\n" + sh.mark_table() +
              "\nThe book never doubles the stress tick: what looks like a double tick is a stress tick followed by the glottal-stop "
              "sign. The italic a is an ordinary a.\nLook under every vowel for a nasal hook and after every syllable for raised "
              "marks; they are small, so enlarge the crop to tell them apart. Leave out punctuation and footnote numbers.\n"
              "If a mark or letter is genuinely unreadable, write [?] in its place rather than guessing.\n")
    for r in sorted((out / rd).glob("reader_*")):
        (r / "PROMPT.txt").write_text(prompt, encoding="utf-8")
    (out / cj).write_text(json.dumps({"key": key, "crops": {g["id"]: g for g in got}}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(got), "wanted,", len(good), "cut,", len(sheets), "sheets; not located:", len(got) - len(good))


def same_marks(sheet, t):
    """One way of writing marks that readers write in two: '' or 'ʾ, and a dot under a mark before or after it."""
    t = sheet.clean(unicodedata.normalize("NFC", t)).strip(" .,;:!?-()+<>“”\"")
    return t.replace("''", "'ʾ").replace("ʾ·", "·ʾ")


def compare(out, sheet):
    """Second readings against the first -> checked.json: {crop id: {first, second, printed, how}}.
    printed is None where a person or a better crop is needed."""
    undot = lambda t: t.replace("·", "")
    res = {}
    for rd, cj in (("readers", "crops.json"), ("readers_settled", "crops_settled.json")):
        c = json.loads((out / cj).read_text())
        read = {}
        for f in (out / rd).glob("reader_*/out/s*.txt"):
            for ln in f.read_text(encoding="utf-8").splitlines():
                m = re.match(r"\s*(\d+):\s*(.*)", ln)
                if m:
                    read[c["key"][f"{f.stem[1:]}:{m[1]}"]] = m[2]
        for k, x in c["crops"].items():
            a, b = same_marks(sheet, x["form"]), same_marks(sheet, read.get(k, "[bad crop]"))
            how = "bad crop" if "bad crop" in b else "agree" if a == b else "dot under tick" if undot(a) == undot(b) \
                else "marks" if sheet.letters(a) == sheet.letters(b) else "letters"
            res[k] = {"first": a, "second": b, "printed": b if how in ("agree", "dot under tick") else None, "how": how,
                      **{q: x[q] for q in ("page", "strip", "line", "gloss", "image", "box")}}
    (out / "checked.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(collections.Counter(v["how"] for v in res.values()))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["group", "crops", "compare"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--settled", action="store_true", help="crops: the words the first readers agreed on, as a check on them")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if a.cmd == "crops":
        return crops(out, settled=a.settled, readers=4 if a.settled else 3)
    if a.cmd == "compare":
        compare(out, load_sheet("speck1934"))
        return
    entries = json.loads(STAGING.read_text(encoding="utf-8"))["catawba_entries"]
    rows, left = group(entries, load_sheet("speck1934"))
    (out / "words.json").write_text(json.dumps({"words": rows, "left": left}, ensure_ascii=False, indent=1), encoding="utf-8")
    c = collections.Counter((w["how"], "settled" if w["settled"] else f"{len(w['look'])} spelling(s)") for w in rows)
    for k, v in sorted(c.items()):
        print(k, v, "words,", sum(len(w["entries"]) for w in rows if (w["how"], "settled" if w["settled"] else f"{len(w['look'])} spelling(s)") == k), "entries")
    print("crops needed", sum(len(w["look"]) for w in rows if not w["settled"]), "| entries with no place", len(left))


if __name__ == "__main__":
    main()
