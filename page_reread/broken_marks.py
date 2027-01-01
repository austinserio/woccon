"""Reading marks that broke up in a poor scan (docs/PAGE_REREAD.md, "Hard scans").

Three steps settled most doubtful nasal hooks in Rudes 2000 (200 dpi, black and white):
1. ``native_strips``  show the reader the scan's own pixels, enlarged without smoothing;
2. let the reader write ``[?]`` after a vowel instead of guessing;
3. ``settle``         look for a clear printing of the same word elsewhere in the source.

``settle`` only ever proposes a reading for a ``[?]``. It never changes a mark that was read clearly,
because authors do print the same word two ways, and a clash goes to a person.
"""
from __future__ import annotations

import difflib
import io
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

HOOK, PLAIN, DOUBT = "hook", "plain", "?"
_HOOKS = "\u0328\u0327"  # ogonek, and the cedilla readers sometimes type for it


def native_strips(doc, page_index: int, strips: int = 8, zoom: int = 2, overlap: float = 0.02,
                  x_range=(0.0, 1.0), rotate: int = 0):
    """Yield (n, PIL image) cut from the page's embedded scan, never re-rendered through the PDF.

    For pages that are one full-page image. ``rotate`` is in degrees counter-clockwise.
    """
    import fitz
    from PIL import Image

    images = doc[page_index].get_images()
    if len(images) != 1:
        raise ValueError(f"page {page_index + 1} holds {len(images)} images; expected one full-page scan")
    im = Image.open(io.BytesIO(fitz.Pixmap(doc, images[0][0]).tobytes("png"))).convert("L")
    if rotate:
        im = im.rotate(rotate, expand=True)
    w, h = im.size
    for n in range(strips):
        c = im.crop((int(w * x_range[0]), max(0, int(h * (n / strips - overlap))),
                     int(w * x_range[1]), min(h, int(h * ((n + 1) / strips + overlap)))))
        yield n, c.resize((c.width * zoom, c.height * zoom), Image.NEAREST)


def bare(word: str) -> str:
    """Letters only: what two printings of one word share when their marks differ."""
    s = unicodedata.normalize("NFD", word.replace("[?]", ""))
    return "".join(c for c in s if c.isalpha() and not unicodedata.combining(c)).lower()


def _same_form(word: str) -> str:
    """What must match for one printing to vouch for another: letters, length dots, glottal stops, and
    the star. Without the star a rebuilt form (*tá·si, Woccon) would vouch for its cousin (tą́si, Catawba)."""
    s = unicodedata.normalize("NFD", word.replace("[?]", ""))
    return ("*" if "*" in word else "") + "".join(c for c in s if (c.isalpha() or c in "·?") and not unicodedata.combining(c)).lower()


def hooks(word: str) -> List[str]:
    """Hook state of each vowel, in order."""
    out, s, i = [], unicodedata.normalize("NFD", word), 0
    while i < len(s):
        i += 1
        if s[i - 1].lower() not in "aeiou":
            continue
        state = PLAIN
        while i < len(s) and unicodedata.combining(s[i]):
            state = HOOK if s[i] in _HOOKS else state
            i += 1
        out.append(DOUBT if s.startswith("[?]", i) else state)
    return out


def _words(text: str) -> List[str]:
    text = re.sub(r"-\n", "", unicodedata.normalize("NFC", text).replace("ʔ", "?").replace("–", "-"))
    return re.findall(r"[^\s‘’“”⟨⟩;=/()|:,]+", text)


def _pairs(read_a: Dict[str, str], read_b: Dict[str, str]):
    marked = re.compile(r"[^\x00-\x7f]|\[\?\]|\*")
    for page in sorted(read_a):
        x, y = _words(read_a[page]), _words(read_b.get(page, ""))
        ops = difflib.SequenceMatcher(None, [bare(w) for w in x], [bare(w) for w in y], autojunk=False)
        for op, i, j, m, n in ops.get_opcodes():
            if op == "equal":
                for a, b in zip(x[i:j], y[m:n]):
                    if bare(a) and (marked.search(a) or marked.search(b)):
                        yield page, a, b


def settle(read_a: Dict[str, str], read_b: Dict[str, str]) -> Dict:
    """Compare two readings ({page: text}) vowel by vowel; look up the doubtful ones elsewhere.

    ``rows`` holds each vowel where the readings differ or either is unsure, with ``elsewhere`` (clear
    printings both readers agree on, at other places) and ``verdict``:
    hook/plain = every clear printing agrees; conflict = they disagree, ask a person; none = no evidence.
    """
    pairs = list(_pairs(read_a, read_b))
    clear = defaultdict(list)
    for k, (page, a, b) in enumerate(pairs):
        if hooks(a) == hooks(b) and DOUBT not in hooks(a):
            clear[_same_form(a)].append((k, page, a))
    counts, rows = Counter(words=len(pairs)), []
    for k, (page, a, b) in enumerate(pairs):
        ha, hb = hooks(a), hooks(b)
        if len(ha) != len(hb):
            counts["skipped"] += 1
            continue
        for v, (s, t) in enumerate(zip(ha, hb)):
            counts["vowels"] += 1
            counts[f"{s}>{t}"] += 1
            if s == t != DOUBT:
                continue
            seen = [(p, w, hooks(w)[v]) for n, p, w in clear[_same_form(a)] if n != k]
            states = {x[2] for x in seen}
            rows.append({"page": page, "a": a, "b": b, "vowel": v, "read_a": s, "read_b": t,
                         "elsewhere": [f"{p}: {w}" for p, w, _ in seen],
                         "verdict": "none" if not states else states.pop() if len(states) == 1 else "conflict"})
    return {"counts": dict(counts), "rows": rows}


def load_run(folders: List[Path]) -> Dict[str, str]:
    """{page: text} from reader folders whose files are named <page>_<strip>.txt.

    Overlap lines may appear twice; ``[cut]`` lines are dropped.
    """
    out: Dict[str, List[str]] = defaultdict(list)
    for f in sorted(x for d in folders for x in (Path(d) / "out").glob("*.txt")):
        page = out[f.stem.rsplit("_", 1)[0]]
        lines = [s.rstrip() for s in f.read_text(encoding="utf-8").splitlines() if s.strip() and not s.rstrip().endswith("[cut]")]
        best = 0
        for k in range(1, min(8, len(lines), len(page)) + 1):
            if all(difflib.SequenceMatcher(None, p, q).ratio() > 0.85 for p, q in zip(page[-k:], lines[:k])):
                best = k
        page += lines[best:]
    return {k: "\n".join(v) for k, v in out.items()}
