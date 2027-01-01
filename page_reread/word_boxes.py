"""Find the printed word an entry was read from, as a box on its PDF page.

The panel shows a reviewer the word itself, not the whole strip. Two things place a word: the
transcriptions of the page strips (accurate spelling, no positions) and the PDF's own text layer
(poor spelling, exact positions). Lining the two up word by word gives each transcribed word its box.
Sources that were never re-read (typed or clean print) are searched in the text layer directly.

Boxes are fractions of the page: [x0, y0, x1, y1].
"""
from __future__ import annotations

import collections
import difflib
import functools
import json
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

Box = List[float]
FOLD = str.maketrans({"ə": "e", "ɪ": "i", "ᴇ": "e", "ɔ": "o", "ŋ": "n", "ɛ": "e", "ʊ": "u", "ı": "i", "æ": "a",
                      "ᵢ": "i", "ᶢ": "", "ʃ": "s", "č": "c", "ɑ": "a", "ʌ": "a", "0": "o", "1": "l"})


def letters(s: str) -> str:
    """Bare a-z letters: what a poor text layer and a careful transcription still have in common."""
    s = unicodedata.normalize("NFD", (s or "").lower()).translate(FOLD)
    return "".join(c for c in unicodedata.normalize("NFD", s) if "a" <= c <= "z")


@functools.lru_cache(maxsize=400_000)
def alike(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.real_quick_ratio() > 0.4 else 0.0


def page_lines(page) -> List[List[Tuple[Box, str]]]:
    """The page's text-layer words grouped into printed lines, top to bottom, left to right."""
    w, h = page.rect.width, page.rect.height
    words = [([x0 / w, y0 / h, x1 / w, y1 / h], t) for x0, y0, x1, y1, t, *_ in page.get_text("words") if t.strip()]
    lines: List[List[Tuple[Box, str]]] = []
    for b, t in sorted(words, key=lambda v: (v[0][1] + v[0][3]) / 2):
        mid = (b[1] + b[3]) / 2
        for ln in reversed(lines[-4:]):
            top = sorted(v[0][1] for v in ln)[len(ln) // 2]
            bottom = sorted(v[0][3] for v in ln)[len(ln) // 2]
            if top + 0.2 * (bottom - top) < mid < bottom - 0.2 * (bottom - top):
                ln.append((b, t))
                break
        else:
            lines.append([(b, t)])
    return [sorted(ln, key=lambda v: v[0][0]) for ln in lines]


def align(tokens: Sequence[str], words: Sequence[str], gap: float = -0.25) -> List[Optional[int]]:
    """For each token the index of the text-layer word it lines up with, keeping reading order."""
    n, m = len(tokens), len(words)
    sc = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        sc[i][0] = i * gap
        for j in range(1, m + 1):
            s = alike(tokens[i - 1], words[j - 1])
            sc[i][j] = max(sc[i - 1][j - 1] + (s if s >= 0.45 else -0.6), sc[i - 1][j] + gap, sc[i][j - 1] + gap * 0.4)
    out: List[Optional[int]] = [None] * n
    i, j = n, max(range(m + 1), key=lambda k: sc[n][k]) if m else 0
    while i and j:
        s = alike(tokens[i - 1], words[j - 1])
        if abs(sc[i][j] - (sc[i - 1][j - 1] + (s if s >= 0.45 else -0.6))) < 1e-9:
            if s >= 0.45:
                out[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif abs(sc[i][j] - (sc[i - 1][j] + gap)) < 1e-9:
            i -= 1
        else:
            j -= 1
    return out


def union(boxes: Sequence[Box]) -> Box:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


class Strip:
    """One transcribed strip with a box for every word that could be placed."""

    def __init__(self, text: str, region: Box, lines, ink=None, interlinear: bool = False):
        self.ink, self.interlinear = ink, interlinear  # interlinear: the English is printed under each word
        self.rows = [ln.replace("[cut]", " ").split() for ln in text.splitlines()]
        flat = [(r, t) for r, ln in enumerate(self.rows) for t in ln if letters(t)]
        x0, y0, x1, y1 = region
        here = [[(b, t) for b, t in ln if x0 <= (b[0] + b[2]) / 2 <= x1 and y0 <= (b[1] + b[3]) / 2 <= y1] for ln in lines]
        words = [(i, b, t) for i, ln in enumerate(here) for b, t in ln if letters(t)]
        self.toks = [t for _, t in flat]
        self.row = [r for r, _ in flat]
        hit = align([letters(t) for t in self.toks], [letters(t) for _, _, t in words])
        self.how = ["matched" if h is not None else None for h in hit]
        self.box: List[Optional[Box]] = [words[h][1] if h is not None else None for h in hit]
        self.line_of = [words[h][0] if h is not None else None for h in hit]
        self.here = here
        if ink is not None:
            self._cut(region, self._bands(region) if not any(self.how) else None)
        self._fill(region)

    def _bands(self, region: Box) -> Dict[int, Tuple]:
        """No text layer here: pair the rows with the lines of ink, trying a line more or less at the top."""
        from page_reread.marks import line_bands

        h, w = self.ink.shape
        y0 = int(region[1] * h)
        bands = line_bands(self.ink[y0:int(region[3] * h), int(region[0] * w):int(region[2] * w)])
        full = [r for r, ln in enumerate(self.rows) if ln]
        best = (9.0, {})
        for off in range(-2, 3):
            pairs = [(r, bands[i + off]) for i, r in enumerate(full) if 0 <= i + off < len(bands)]
            if len(pairs) < 0.6 * len(full) or not pairs:
                continue
            miss = [min(1.0, cut_line(self.ink, [region[0], (y0 + a) / h, region[2], (y0 + b) / h], self.rows[r])[1]) for r, (a, b) in pairs]
            score = sum(miss) / len(miss) + 0.1 * (len(full) - len(pairs))
            if score < best[0]:
                best = (score, {r: ((y0 + a) / h, (y0 + b) / h, None, 9) for r, (a, b) in pairs})
        return best[1]

    def _cut(self, region: Box, given: Optional[Dict] = None) -> None:
        """Take each word's box from the ink of its line; the text layer only says which line that is."""
        full = [r for r, ln in enumerate(self.rows) if ln]
        at = dict(given or {})
        for r in full if not given else []:
            ks = [k for k, q in enumerate(self.row) if q == r and self.how[k] == "matched"]
            if ks:
                ln, n = collections.Counter(self.line_of[k] for k in ks).most_common(1)[0]
                u = [sorted(b[i] for b, _ in self.here[ln])[len(self.here[ln]) // 2] for i in (1, 3)]
                at[r] = (u[0], u[1], ln, n)
        solid = [r for r in full if r in at and (at[r][3] > 1 or len(self.rows[r]) < 4)]
        for i, r in enumerate(full if not given else []):  # a line the text layer lacks lies evenly between its neighbours
            if r in solid:
                continue
            up = next((q for q in reversed(full[:i]) if q in solid), None)
            dn = next((q for q in full[i + 1:] if q in solid), None)
            j = full.index
            if up is not None and dn is not None:
                f = (i - j(up)) / (j(dn) - j(up))
                y = [at[up][c] + f * (at[dn][c] - at[up][c]) for c in (0, 1)]
            else:
                near = [q for q in solid if q != up and q != dn][-1:] if up is not None else [q for q in solid if q != dn][:1]
                base = up if up is not None else dn
                if base is None or not near:
                    continue
                step = (at[base][0] - at[near[0]][0]) / (j(base) - j(near[0]))
                y = [at[base][c] + step * (i - j(base)) for c in (0, 1)]
            if region[1] - 0.005 <= (y[0] + y[1]) / 2 <= region[3] + 0.005:
                at[r] = (y[0], y[1], None, 0)
        for r, (y0, y1, ln, _) in at.items():
            y0, y1 = line_height(self.ink, y0, y1, region[0], region[2])
            toks = self.rows[r]
            boxes, miss = cut_line(self.ink, [region[0], y0, region[2], y1], toks)
            ks = [k for k, q in enumerate(self.row) if q == r]
            if boxes is None or miss > 0.3:
                continue
            word_boxes = [b for b, t in zip(boxes, toks) if letters(t)]
            for k, b in zip(ks, word_boxes):
                self.box[k], self.how[k] = b, "matched"
                self.line_of[k] = ln if ln is not None else -1 - r
                self.fit = getattr(self, "fit", {})
                self.fit[k] = round(miss, 2)

    def _fill(self, region: Box) -> None:
        """A word the text layer missed sits between its neighbours on the same printed line."""
        by_row = collections.defaultdict(list)
        for k, r in enumerate(self.row):
            by_row[r].append(k)
        for ks in by_row.values():
            known = [k for k in ks if self.how[k] == "matched"]
            if not known:
                continue
            ln = collections.Counter(self.line_of[k] for k in known).most_common(1)[0][0]
            if ln is None or ln < 0:
                continue
            known = [k for k in known if self.line_of[k] == ln]
            row = union([self.box[k] for k in known])
            edge = union([b for b, _ in self.here[ln]])
            for k in ks:
                if self.box[k] is not None:
                    continue
                left = max((j for j in known if j < k), default=None)
                right = min((j for j in known if j > k), default=None)
                a = self.box[left][2] if left is not None else min(edge[0], row[0])
                z = self.box[right][0] if right is not None else max(edge[2], row[2])
                run = [j for j in ks if (left is None or j > left) and (right is None or j < right)]
                size = [len(self.toks[j]) + 1 for j in run]
                if z - a < 0.006:
                    continue
                at = run.index(k)
                self.box[k] = [a + (z - a) * sum(size[:at]) / sum(size), row[1], a + (z - a) * sum(size[:at + 1]) / sum(size), row[3]]
                self.how[k] = "between" if left is not None and right is not None else "edge"
                self.line_of[k] = ln

    def find(self, form: str, line: Optional[int] = None, gloss: str = "", floor: float = 0.75) -> Optional[Dict]:
        """Best place for ``form`` in this strip. ``line`` is the transcribed line it was read on."""
        want = [letters(t) for t in form.split() if letters(t)]
        if not want:
            return None
        whole, best = "".join(want), None
        exact = unicodedata.normalize("NFC", form)
        near = set(letters(g) for g in re.findall(r"[^\W\d_]+", gloss) if len(letters(g)) > 2)
        join = lambda span: "".join(letters(self.toks[j]) for j in span)

        def share(span):
            rows = range(self.row[span[0]], self.row[span[-1]] + 2)
            said = {letters(t) for r in rows if r < len(self.rows) for t in self.rows[r]}
            return len(near & said) / len(near) if near else 0.0

        for n in {len(want), len(want) + 1, max(1, len(want) - 1), len(want) + 2}:
            for k in range(len(self.toks) - n + 1):
                span = range(k, k + n)
                s = alike(whole, join(span))
                if s < floor:
                    continue
                score = 1.5 * s
                if unicodedata.normalize("NFC", " ".join(self.toks[j] for j in span)).strip(".,;:!?\"“”()[]") == exact:
                    score += 0.3
                if line is not None and line in {self.row[j] for j in span}:
                    score += 0.25
                if near:
                    under = self.interlinear and any(self.box[j] for j in span)
                    score += (0.5 if self._gloss_under(span, near) else 0.0) if under else 0.25 * share(span)
                if best is None or score > best[0] + 1e-9:
                    best = (score, s, span)
        if best is None:
            return None
        score, s, span = best
        while len(span) > 1:  # drop a neighbour that only got in for its meaning
            trimmed = max((span[1:], span[:-1]), key=lambda v: alike(whole, join(v)))
            if alike(whole, join(trimmed)) < s:
                break
            span, s = trimmed, alike(whole, join(trimmed))
        got = [j for j in span if self.box[j]]
        out = {"score": round(score, 3), "gloss": round(share(span), 2), "sim": round(s, 2),
               "read": " ".join(self.toks[j] for j in span), "row": self.row[span[0]], "box": None, "how": "no box",
               "under": self._gloss_under(span, near) if self.interlinear and near and got else None}
        if got:
            pieces = [union([self.box[j] for j in got if self.row[j] == r]) for r in sorted({self.row[j] for j in got})]
            out["box"], out["rest"] = pieces[0], pieces[1:]  # a word broken over a line has a piece on each
            kinds = {self.how[j] for j in got}
            out["how"] = "matched" if kinds == {"matched"} and len(got) == len(span) else "between" if "edge" not in kinds else "edge"
            fits = [getattr(self, "fit", {}).get(j) for j in got]
            out["fit"] = None if None in fits else max(fits)
        return out

    def _gloss_under(self, span, near) -> bool:
        b = [self.box[j] for j in span if self.box[j]]
        if not b:
            return False
        u = union(b)
        h = u[3] - u[1]
        for ln in self.here:
            for bx, t in ln:
                if 0.2 * h < (bx[1] + bx[3]) / 2 - (u[1] + u[3]) / 2 < 3.2 * h and bx[0] < u[2] + 0.01 and bx[2] > u[0] - 0.01 and letters(t) in near:
                    return True
        return False


def search_lines(lines, form: str, gloss: str = "", floor: float = 0.72, reach: int = 1) -> List[Dict]:
    """Places on one page whose text layer reads like ``form``, best first. A nearby meaning counts for it."""
    whole = "".join(letters(t) for t in form.split())
    near = {letters(g) for g in re.findall(r"[^\W\d_]+", gloss) if len(letters(g)) > 2}
    n = max(1, len(form.split()))
    out = []
    for i, ln in enumerate(lines):
        around = {letters(t) for l2 in lines[max(0, i - reach):i + reach + 1] for _, t in l2}
        for size in range(1, n + 3):
            for k in range(len(ln) - size + 1):
                part = ln[k:k + size]
                s = alike(whole, "".join(letters(t) for _, t in part))
                if s >= floor:
                    share = len(near & around) / len(near) if near else 0.0
                    out.append({"score": round(1.5 * s + 0.4 * share, 3), "sim": round(s, 2), "gloss": round(share, 2), "line": i,
                                "read": " ".join(t for _, t in part), "box": union([b for b, _ in part])})
    return sorted(out, key=lambda r: -r["score"])


def runs(run_dirs: Sequence[Path]) -> Dict[Tuple[int, float, float, float], List[str]]:
    """Every transcription of each strip, keyed by (page, y0, x0, x1) as the entries record it."""
    out: Dict = collections.defaultdict(list)
    for d in map(Path, run_dirs):
        m = json.loads((d / "manifest.json").read_text())
        cols = m.get("columns") or [m.get("x_range", [0.0, 1.0])]
        per = m.get("strips_per_column") or m.get("strips_per_page", 6)
        lap = float(m.get("overlap", 0.03))
        for f in sorted(d.glob("reader_*/out/p*.txt")):
            p, n = re.match(r"p(\d+)_(\d+)", f.stem).groups()
            c, k = divmod(int(n), per)
            if c < len(cols):
                out[(int(p), int(n), round(cols[c][0], 3), round(cols[c][1], 3))].append(f.read_text(encoding="utf-8"))
    return out


# --- lining the text layer up with the ink -----------------------------------------------------------
# Scanned journals often carry a text layer that is slightly scaled and shifted against the picture.

def page_ink(page, dpi: int = 150):
    import fitz
    import numpy as np

    pm = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), colorspace=fitz.csGRAY, alpha=False)
    a = np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.stride)[:, :pm.width].astype(float)
    paper = np.percentile(a, 80)
    return a < min(170.0, paper * 0.68)


def calibrate(ink, lines) -> Tuple[float, float, float, float]:
    """(ax, bx, ay, by) taking text-layer fractions to the ink: the fit that puts ink inside the word
    boxes and leaves the spaces between words, and between lines, empty."""
    import numpy as np

    h, w = ink.shape
    s = np.zeros((h + 1, w + 1))
    s[1:, 1:] = ink.cumsum(0).cumsum(1)
    boxes = np.array([b for ln in lines for b, t in ln if len(letters(t)) > 1])
    if len(boxes) < 8:
        return 1.0, 0.0, 1.0, 0.0
    gaps = np.array([[a[0][2], a[0][1], b[0][0], a[0][3]] for ln in lines for a, b in zip(ln, ln[1:]) if 0.001 < b[0][0] - a[0][2] < 0.05] or [[0, 0, 0, 0]])

    def dens(q, ax, bx, ay, by):
        x0 = np.clip((q[:, 0] * ax + bx) * w, 0, w).astype(int)
        x1 = np.clip((q[:, 2] * ax + bx) * w, 0, w).astype(int)
        y0 = np.clip((q[:, 1] * ay + by) * h, 0, h).astype(int)
        y1 = np.clip((q[:, 3] * ay + by) * h, 0, h).astype(int)
        area = np.maximum(1, (x1 - x0) * (y1 - y0))
        return float((s[y1, x1] - s[y0, x1] - s[y1, x0] + s[y0, x0]).sum() / area.sum())

    def score(p):
        return dens(boxes, *p) - 0.7 * dens(gaps, *p)

    best = (1.0, 0.0, 1.0, 0.0)
    for wide, wide_b, n in ((0.18, 0.05, 61), (0.03, 0.012, 31), (0.03, 0.012, 31), (0.004, 0.003, 13)):
        for axis in (1, 0):
            span_a, span_b = wide, wide_b
            if axis:  # lines repeat down the page, so a big vertical shift would only land on the wrong line
                span_a, span_b = min(wide, 0.006), min(span_b, 0.006)
            c = list(best)
            ia, ib = (2, 3) if axis else (0, 1)
            top = (score(best) + 1e-6, best)
            for a in np.linspace(c[ia] - span_a, c[ia] + span_a, n):
                mid = c[ia] * 0.5 + c[ib]  # keep the page centre fixed while the scale changes
                for off in np.linspace(-span_b, span_b, n):
                    q = list(c)
                    q[ia], q[ib] = float(a), float(mid - a * 0.5 + off)
                    v = score(q)
                    if v > top[0]:
                        top = (v, tuple(q))
            best = top[1]
    return best


def recut(ink, lines, limit: float = 0.22):
    """The same lines with word boxes taken from the ink wherever the words fit it."""
    out = []
    for ln in lines:
        u = union([b for b, _ in ln])
        y0, y1 = (sorted(b[i] for b, _ in ln)[len(ln) // 2] for i in (1, 3))
        y0, y1 = line_height(ink, y0, y1, max(0.0, u[0]), min(1.0, u[2]))
        boxes, miss = cut_line(ink, [max(0.0, u[0] - 0.02), y0, min(1.0, u[2] + 0.02), y1], [t for _, t in ln])
        out.append([(b, t) for b, (_, t) in zip(boxes, ln)] if boxes and miss <= limit else ln)
    return out


def shifted(lines, cal):
    ax, bx, ay, by = cal
    return [[([b[0] * ax + bx, b[1] * ay + by, b[2] * ax + bx, b[3] * ay + by], t) for b, t in ln] for ln in lines]


def snap(ink, box: Box) -> Box:
    """Grow or trim a box to the whole printed word(s) it lies on."""
    import numpy as np

    h, w = ink.shape
    x0, y0, x1, y1 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    tall = max(4.0, y1 - y0)
    pad = 1.6 * tall
    a, z = int(max(0, x0 - pad)), int(min(w, x1 + pad))
    top, bot = int(max(0, y0 + 0.18 * tall)), int(min(h, y1 - 0.12 * tall))
    cols = np.flatnonzero(ink[top:bot, a:z].any(0))
    if not len(cols):
        return box
    space = max(2, 0.17 * tall)
    cuts = np.flatnonzero(np.diff(cols) > space)
    runs_ = list(zip([cols[0], *cols[cuts + 1]], [*cols[cuts], cols[-1]]))
    keep = []
    for r0, r1 in runs_:
        r0, r1 = r0 + a, r1 + a + 1
        over = min(r1, x1) - max(r0, x0)
        if over > 0.5 * min(r1 - r0, x1 - x0):
            keep.append((r0, r1))
    if not keep:
        return box
    n0, n1 = min(k[0] for k in keep), max(k[1] for k in keep)
    if n1 - n0 > 1.5 * (x1 - x0) + tall:  # ran into the next word: trust the text layer instead
        n0, n1 = max(n0, x0 - 0.2 * tall), min(n1, x1 + 0.2 * tall)
    return [round(float(v), 5) for v in (n0 / w, box[1], n1 / w, box[3])]


def grow(ink, box: Box, reach: float = 2.5) -> Box:
    """Move an edge that cuts through a word out to the end of its ink; boxes that already end in space stay put."""
    h, w = ink.shape
    y0, y1 = box[1] * h, box[3] * h
    tall = max(4.0, y1 - y0)
    dark = ink[int(max(0, y0 + 0.2 * tall)):int(min(h, y1 - 0.2 * tall)), :].any(0)
    space = max(2, int(round(0.13 * tall)))

    def out(x: int, step: int) -> int:
        end, blank, k = x, 0, x
        while 0 <= k < w and abs(k - x) <= reach * tall:
            if dark[k]:
                end, blank = k, 0
            else:
                blank += 1
                if blank > space:
                    return end
            k += step
        return x if abs(k - x) > reach * tall else end  # ran on too far: not one word, leave it

    a, z = int(round(box[0] * w)), int(round(box[2] * w)) - 1
    na, nz = min(a, out(a, -1)), max(z, out(z, 1))
    return [na / w if na < a else box[0], box[1], (nz + 1) / w if nz > z else box[2], box[3]]


WIDE, THIN = set("mwMWʷ—"), set("iljtfrI.,;:'’‘ʾʿ·!()[]|ıɪ")


def _size(tok: str) -> float:
    n = 0.0
    for c in unicodedata.normalize("NFD", tok):
        if not unicodedata.combining(c):
            n += 1.5 if c in WIDE else 0.55 if c in THIN else 1.35 if c.isupper() else 1.0
    return max(0.5, n)


def cut_line(ink, band: Box, tokens: Sequence[str]):
    """Boxes for the words of one printed line, from its ink and its transcription: the spaces are the
    widest gaps that also leave each word about as wide as its letters. Returns (boxes, misfit);
    misfit is the mean error in word width, as a share of the word (under 0.2 is a clean fit)."""
    import numpy as np

    h, w = ink.shape
    y0, y1 = int(max(0, band[1] * h)), int(min(h, band[3] * h))
    x0, x1 = int(max(0, band[0] * w)), int(min(w, band[2] * w))
    tall = max(4, y1 - y0)
    part = ink[y0 + int(0.15 * tall):y1 - int(0.12 * tall), x0:x1]
    if not part.size:
        return None, 9.0
    part = part & (part.mean(0) < 0.93)  # table rules
    cols = np.flatnonzero(part.any(0))
    n = len(tokens)
    if not len(cols) or not n:
        return None, 9.0
    cuts = np.flatnonzero(np.diff(cols) > 1)
    runs_ = [(int(a), int(b) + 1) for a, b in zip([cols[0], *cols[cuts + 1]], [*cols[cuts], cols[-1]])]
    if len(runs_) < n:
        return None, 9.0
    size = [_size(t) for t in tokens]
    gap = [runs_[i + 1][0] - runs_[i][1] for i in range(len(runs_) - 1)]
    wide = sorted(gap, reverse=True)[:n - 1]
    unit = (sum(b - a for a, b in runs_) + sum(g for g in gap if g not in wide)) / sum(size)
    R, INF = len(runs_), 1e9
    for _ in range(2):
        cost = [[INF] * (R + 1) for _ in range(n + 1)]
        back = [[0] * (R + 1) for _ in range(n + 1)]
        cost[0][0] = 0.0
        for t in range(1, n + 1):
            want = size[t - 1] * unit
            for e in range(t, R - (n - t) + 1):
                for s in range(e - 1, t - 2, -1):
                    wd = runs_[e - 1][1] - runs_[s][0]
                    if wd > 2.2 * want + 1.5 * tall and s < e - 1:
                        break
                    if cost[t - 1][s] >= INF:
                        continue
                    inner = max((gap[i] for i in range(s, e - 1)), default=0)
                    c = cost[t - 1][s] + ((wd - want) / (0.25 * want + 0.12 * tall)) ** 2 + 6.0 * (inner / tall) ** 2
                    if s:
                        c -= 6.0 * min(0.6, gap[s - 1] / tall)
                    if c < cost[t][e]:
                        cost[t][e], back[t][e] = c, s
        if cost[n][R] >= INF:
            return None, 9.0
        spans, e = [], R
        for t in range(n, 0, -1):
            s = back[t][e]
            spans.append((runs_[s][0], runs_[e - 1][1]))
            e = s
        spans.reverse()
        unit = sum(b - a for a, b in spans) / sum(size)
    miss = float(np.mean([abs((b - a) - s * unit) / max(s * unit, 0.4 * tall) for (a, b), s in zip(spans, size)]))
    return [[(x0 + a) / w, band[1], (x0 + b) / w, band[3]] for a, b in spans], miss


def line_height(ink, y0: float, y1: float, x0: float, x1: float) -> Tuple[float, float]:
    """Fit a line's top and bottom to its ink, starting from an approximate position."""
    import numpy as np

    h, w = ink.shape
    tall = (y1 - y0) * h
    a, b = int(max(0, y0 * h - 0.45 * tall)), int(min(h, y1 * h + 0.45 * tall))
    prof = ink[a:b, int(x0 * w):int(x1 * w)].sum(1).astype(float)
    if not len(prof) or prof.max() == 0:
        return y0, y1
    on = prof > max(1.0, 0.012 * prof.max())
    mid = int((y0 + y1) / 2 * h) - a
    if not on[min(mid, len(on) - 1)]:
        return y0, y1
    t = mid
    while t > 0 and on[t - 1]:
        t -= 1
    e = mid
    while e < len(on) - 1 and on[e + 1]:
        e += 1
    t, e = max(t, mid - int(0.75 * tall)), min(e, mid + int(0.75 * tall))
    return ((a + t - 1) / h, (a + e + 2) / h) if (e - t) > 0.45 * tall else (y0, y1)


def table_cell(ink, y0: float, y1: float, column: int, x0: float = 0.0, x1: float = 1.0) -> Optional[Box]:
    """The ink of one cell in a printed table row, counting cells from the left."""
    import numpy as np

    h, w = ink.shape
    y0, y1 = line_height(ink, y0, y1, x0, x1)
    tall = (y1 - y0) * h
    cols = np.flatnonzero(ink[int(y0 * h + 0.15 * tall):int(y1 * h - 0.12 * tall), int(x0 * w):int(x1 * w)].any(0)) + int(x0 * w)
    if not len(cols):
        return None
    cuts = np.flatnonzero(np.diff(cols) > 0.9 * tall)
    cells = list(zip([cols[0], *cols[cuts + 1]], [*cols[cuts], cols[-1]]))
    return [cells[column][0] / w, y0, (cells[column][1] + 1) / w, y1] if len(cells) > column else None


def likeliest(texts: Dict, forms: Sequence[str], gloss: str, pages=None, top: int = 4) -> List[Tuple]:
    """The strips whose transcription best matches a form and its meaning, from the text alone (quick)."""
    near = {letters(g) for g in re.findall(r"[^\W\d_]+", gloss) if len(letters(g)) > 2}
    ranked = []
    for key, versions in texts.items():
        if pages and key[0] not in pages:
            continue
        best = 0.0
        for text in versions:
            rows = [[letters(t) for t in ln.split()] for ln in text.splitlines()]
            flat = [(t, r) for r, ln in enumerate(rows) for t in ln if t]
            for form in forms:
                want = [letters(t) for t in form.split() if letters(t)]
                whole = "".join(want)
                for n in {len(want), len(want) + 1, max(1, len(want) - 1)}:
                    for k in range(len(flat) - n + 1):
                        part = "".join(t for t, _ in flat[k:k + n])
                        if abs(len(part) - len(whole)) > 0.5 * len(whole) + 1:
                            continue
                        s = alike(whole, part)
                        if s < 0.55:
                            continue
                        said = {t for r in range(flat[k][1], flat[k + n - 1][1] + 2) if r < len(rows) for t in rows[r]}
                        best = max(best, s + 0.6 * (len(near & said) / len(near) if near else 0.0))
        if best:
            ranked.append((best, key))
    return [k for _, k in sorted(ranked, key=lambda v: -v[0])[:top]]
