"""Cut the settled words of Taukchiray's dictionary out of its pages, as training lines for the local page reader.

    python -m page_reread.dictionary_lines <run> <out folder> [--write] [--pages 01_002]
    python -m page_reread.dictionary_lines sheets <out folder> <check folder>    numbered pictures with their text, for a check by eye
    python -m page_reread.dictionary_lines checked <out folder> <check folder>   takes the check's BAD.txt files out, splits train and test

One line is a Catawba form with its respelling, as they stand side by side. The rows are found by the ink alone; they are then matched to the
page's forms in order, by width. A page goes in only if every form finds its row and no row that looks like a form is left over; nothing is guessed.
"""
from __future__ import annotations

import collections
import concurrent.futures as cf
import hashlib
import json
import re
import sys
import unicodedata as u
from pathlib import Path

from page_reread.dictionary import answer, lines, load, pair, readings

LETTERS = lambda s: max(1, sum(.45 if c in "·′’‘!ʔ.,-ilI' " else 1 for c in u.normalize("NFD", s) if not u.combining(c)))


def bands(mask):
    """[(top, bottom, [(left, right), ...], ink labels)], labelled picture: the rows of writing, long strokes and brackets taken out."""
    import numpy as np
    from scipy import ndimage as nd
    lab, n = nd.label(mask, np.ones((3, 3)))
    boxes = []
    for i, (sy, sx) in enumerate(nd.find_objects(lab), 1):
        h, w = sy.stop - sy.start, sx.stop - sx.start
        if h * w < 12 or h > 110 or (w > 45 and h < 14) or (w > 70 and (lab[sy, sx] == i).mean() < .16): continue
        boxes.append((sy.start, sy.stop, sx.start, sx.stop, i))
    rows = []
    for b in sorted((b for b in boxes if b[1] - b[0] >= 14), key=lambda b: b[0] + b[1]):
        c = (b[0] + b[1]) / 2                                # letters whose middles lie close together make a row
        if rows and c - rows[-1][1] < 26: rows[-1][0].append(b); rows[-1][1] = sum((q[0] + q[1]) / 2 for q in rows[-1][0]) / len(rows[-1][0])
        else: rows.append([[b], c])
    mid = lambda b: (b[0] + b[1]) / 2
    side = lambda b, q: max(0, b[2] - q[3], q[2] - b[3])     # how far apart two pieces stand, left to right
    for _ in range(2):                                       # rows slope: a letter belongs with the letters beside it, not with the row's average
        placed = [(b, k) for k, r in enumerate(rows) for b in r[0]]
        new = [[] for _ in rows]
        for b, k in placed:
            near = [(abs(mid(b) - mid(q)) + side(b, q) / 4, j) for q, j in placed if q is not b and side(b, q) < 160]
            by = {}
            for d, j in sorted(near): by.setdefault(j, []).append(d)
            new[min(by, key=lambda j: sum(by[j][:3]) / len(by[j][:3])) if by else k].append(b)
        rows = [[r, sum(map(mid, r)) / len(r)] for r in new if r]
    letters = [(q, r) for r in rows for q in r[0]]
    for b in boxes:                                          # hooks, dots and ticks go to the letter they stand closest to
        if b[1] - b[0] < 14 and letters:
            d, r = min(((side(b, q) + max(0, b[0] - q[1], q[0] - b[1]), r) for q, r in letters), key=lambda t: t[0])
            if d < 40: r[0].append(b)
    out = []
    for bs, _ in rows:
        bs.sort(key=lambda b: b[2]); parts = []
        for b in bs:
            if parts and b[2] - parts[-1][1] < 34: parts[-1][1] = max(parts[-1][1], b[3])
            else: parts.append([b[2], b[3]])
        parts = [p for p in parts if p[1] - p[0] > 12]
        if parts: out.append((min(b[0] for b in bs), max(b[1] for b in bs), parts, [b[4] for b in bs]))
    return out, lab


SKIP_TEXT, SKIP_ROW = .45, .3


def place(items, rows, unit):
    """(cost, {form number: (cost, row, left, right)}): every row of text on the page against every row of ink, in order. A form can't be skipped."""
    INF = 1e9
    off = lambda px, text: abs(px / unit / LETTERS(text) - 1)
    def fit(it, row):
        ps = row[2]
        if it[0] is None:                                    # other writing: all the ink of the row together
            return min(1., off(sum(b - a for a, b in ps), it[1])), 0, 0
        eng, f, r = it[1:]; best = (INF, 0, 0)
        lead = len(ps) - (2 if r else 1)
        if lead < (1 if eng else 0): return best
        a, b = (ps[-2], ps[-1]) if r else (ps[-1], None)
        c = [off(a[1] - a[0], f)] + ([off(b[1] - b[0], r)] if r else [])
        if eng: c.append(min(.6, off(sum(q - p for p, q in ps[:lead]), eng)))
        elif lead: c.append(.3)
        return max(sum(c) / len(c), max(c[:2 if r else 1]) * .8), a[0], ps[-1][1]
    n, m = len(items), len(rows)
    cost = [[fit(it, row) for row in rows] for it in items]
    D = [[j * SKIP_ROW for j in range(m + 1)]] + [[INF] * (m + 1) for _ in range(n)]
    for i in range(1, n + 1):
        gap = SKIP_TEXT if items[i - 1][0] is None else INF
        D[i][0] = D[i - 1][0] + gap
        for j in range(1, m + 1):
            D[i][j] = min(D[i][j - 1] + SKIP_ROW, D[i - 1][j] + gap, D[i - 1][j - 1] + cost[i - 1][j - 1][0])
    if D[n][m] >= INF: return None
    out, i, j = {}, n, m
    while i and j:
        if D[i][j] == D[i][j - 1] + SKIP_ROW: j -= 1
        elif D[i][j] == D[i - 1][j - 1] + cost[i - 1][j - 1][0]:
            if items[i - 1][0] is not None: out[items[i - 1][0]] = (cost[i - 1][j - 1][0], j - 1, *cost[i - 1][j - 1][1:])
            i -= 1; j -= 1
        else: i -= 1
    return D[n][m], out


def cut(job):
    import numpy as np
    from PIL import Image
    page, picture, items, sure, dest = job
    if not sure: return page, "no forms", []
    im = Image.open(picture).convert("L")
    rows, lab = bands(np.asarray(im) < 130)
    tries = [t for t in (place(items, rows, unit) for unit in range(15, 33, 2)) if t]
    if not tries: return page, "rows not found", []
    got = min(tries, key=lambda t: t[0])[1]
    if sum(g[0] for g in got.values()) / len(got) > .2: return page, "widths don't fit", []
    mid = sorted(g[2] for g in got.values())[len(got) // 2]
    out = []
    for n, (c, k, a, b) in got.items():
        form, resp, ok = sure[n]
        top, bottom, _, own = rows[k]
        if not ok or c > .25 or abs(a - mid) > 260 or bottom - top > 130: continue
        box = (max(0, a - 14), max(0, top - 8), min(im.width, b + 14), min(im.height, bottom + 10))
        name = f"{page}_{n:02d}.png"
        if dest:
            px = np.asarray(im).copy()[box[1]:box[3], box[0]:box[2]]; l = lab[box[1]:box[3], box[0]:box[2]]
            from scipy import ndimage as nd
            px[nd.binary_dilation((l > 0) & ~np.isin(l, own), iterations=2) & ~np.isin(l, own)] = 255      # ink of the rows above and below
            Image.fromarray(px).save(Path(dest, name))
        out.append({"image": name, "text": f"{form} {resp}".strip(), "page": page, "fit": round(c, 3)})
    return page, "kept", out


def jobs(run, dest, only=None):
    """Every page with its rows of text. A form is sure only if both readers, or the settling reader, are sure of it, tick included."""
    done = load(run)
    for page, a, b in readings(run):
        if only and page not in only: continue
        items, sure = [], []
        for i, (x, y, ok) in enumerate(pair(a, b)):
            ans = None if ok else answer(done, page, i, x, y)
            if ans == "": continue
            t = lines(ans.removesuffix(" ?"))[0] if ans else x or y
            if t[0] == "FORM" and t[1][1]:
                e, f, r = t[1]; e = e.split(" / ")
                items += [(None, z) for z in e[:-1] if z]
                items.append((len(sure), e[-1], f, r))
                same = (x[1][1:] == y[1][1:]) if ok else bool(ans) and not ans.endswith(" ?")
                sure.append((f, r, same and "[?]" not in f + r and " / " not in f + r))
            elif t[0] == "PARTS":
                items.append((None, " ".join(q.split("=", 1)[-1].strip() for q in t[1][0].split(";")) or "x"))
            else:
                items += [(None, z) for z in " ".join(t[1]).split(" / ") if z.strip()]
        yield page, str(Path(run, f"folder{page[:2]}_reader1", "pages", f"{page}.jpg")), items, sure, dest


UNCLEAR = re.compile("[īîĪÎ]")   # he often writes the dot of i as a dash, so these three can't be told apart
CHECK = """Each sheet in sheets/ shows numbered cut-outs from a handwritten Catawba dictionary, 3 across. Under each cut-out, in blue, is the text it is
supposed to show: a Catawba form, then (if there is one) the author's respelling to its right.

Look at every sheet (open each picture; zoom in by cropping and enlarging whenever anything is small or doubtful) and list each cut-out whose picture does
NOT match its text:
- another word, or an English word, is shown; or a second row of writing or part of one is in the picture
- a letter or a mark that the text has is cut off or missing in the picture (hook under a vowel, dot, raised tick or comma, bar, breve, accent, !)
- the picture has a letter or mark that the text lacks
A stress tick is written either over its vowel or just after it: that alone is never a mismatch. Nor are faint specks, a stray thin line far from the
letters, or uneven spacing. His one-loop a and his curled \u0251 are different letters, so are \u0259 and e.

Write BAD.txt in this folder: one line for each mismatch, "number | what is wrong". If a sheet has none, write nothing for it. End with a line
"sheets seen: ..." naming every sheet you opened. Keep crops and scripts in this folder and delete them at the end.
"""


def sheets(out, dest, per=48, folders=8):
    """Numbered sheets for readers to check, spread over reader folders."""
    from PIL import Image, ImageDraw, ImageFont
    rows = [json.loads(x) for x in Path(out, "lines.jsonl").read_text(encoding="utf-8").splitlines()]
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 24)
    n = -(-len(rows) // per)
    for k in range(n):
        d = Path(dest, f"check{k * folders // n + 1:02d}"); (d / "sheets").mkdir(parents=True, exist_ok=True)
        (d / "PROMPT.txt").write_text(CHECK, encoding="utf-8")
        im = Image.new("RGB", (1800, per // 3 * 124), "white"); dr = ImageDraw.Draw(im)
        for j, r in enumerate(rows[k * per:(k + 1) * per]):
            x, y = j % 3 * 600, j // 3 * 124
            c = Image.open(Path(out, r["image"])).convert("RGB"); c.thumbnail((585, 84)); im.paste(c, (x + 8, y + 2))
            dr.text((x + 8, y + 88), f"{k * per + j}.  {r['text']}", font=font, fill=(0, 0, 220)); dr.line((x, y + 122, x + 600, y + 122), fill=(200, 200, 200))
        im.save(d / "sheets" / f"sheet{k + 1:03d}.png")
    return n


def checked(out, dest, test=3):
    """Whole folders are held back for testing: copies of a sheet are always filed in one folder, so none can be on both sides."""
    rows = [json.loads(x) for x in Path(out, "lines.jsonl").read_text(encoding="utf-8").splitlines()]
    bad = set()
    for d in sorted(Path(dest).glob("check*")):
        bad |= {int(x.split("|")[0].strip(" .")) for x in (d / "BAD.txt").read_text(encoding="utf-8").splitlines() if x.split("|")[0].strip(" .").isdigit()}
    held = sorted(sorted({r["page"][:2] for r in rows}, key=lambda f: hashlib.sha256(f"taukchiray:{f}".encode()).hexdigest())[:test])
    n = collections.Counter()
    for split in ("train", "test"):
        keep = [r | {"source": "taukchiray", "split": split, "marked": any(ord(c) > 127 for c in r["text"]), "label": "double_read_agreed"}
                for i, r in enumerate(rows) if i not in bad and not UNCLEAR.search(u.normalize("NFC", r["text"])) and (r["page"][:2] in held) == (split == "test")]
        Path(out, f"{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")
        n[split], n[split + " with marks"] = len(keep), sum(r["marked"] for r in keep)
    return f"{len(bad)} taken out; folders held back {held}; {dict(n)}"


if __name__ == "__main__":
    if sys.argv[1] in ("sheets", "checked"):
        print({"sheets": sheets, "checked": checked}[sys.argv[1]](*sys.argv[2:4])); sys.exit()
    a = sys.argv[1:]
    only = set(a[a.index("--pages") + 1].split(",")) if "--pages" in a else None
    dest = Path(a[1]); dest.mkdir(parents=True, exist_ok=True)
    why, rows = collections.Counter(), []
    with cf.ProcessPoolExecutor() as pool:
        for page, how, got in pool.map(cut, jobs(a[0], str(dest) if "--write" in a else None, only), chunksize=8):
            why[how] += 1; rows += got
    print(dict(why), len(rows), "lines")
    if "--write" in a: (dest / "lines.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
