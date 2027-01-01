#!/usr/bin/env python3
"""Speck 1913 as word entries: each Catawba word of his texts with the English he set under it, and the words his notes explain.

    python scripts/build_speck1913_words.py          # writes data/page_reread/speck1913_20261230/collected/words.json
    python scripts/build_speck1913_words.py --check  # is that file up to date?

In the texts each Catawba line has its English under it, lined up by column, sometimes over two or three lines. A word is kept only when
exactly one English cell starts where it starts. Anything else is counted and left out, never guessed. The form is copied as printed, less
his note numbers and the punctuation around it.
"""
import json
import re
import sys
import unicodedata as u
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "data/page_reread/speck1913_20261230/collected"
SIGNS = re.compile("[ᴀᴇᵋⁿʽ′\u0301\u0304ñāēīōūáéíóúâë]")
wide = lambda x: sum(u.category(c) != "Mn" for c in x)        # an accent set over a letter takes no column
cells = lambda line, accents=True: [((m.start() if accents else wide(line[:m.start()])), m[0]) for m in re.finditer(r"\S+(?: \S+)*", line)]
tidy = lambda s: re.sub(r"\^\d+", "", s).strip(" .,;:!?\"'—“”‘’").strip()


def is_catawba(line):
    w = [x for x in re.split(r"[\s—]+", line) if re.search(r"[^\W\d_]", x)]
    return bool(w) and sum(bool(SIGNS.search(x)) for x in w) >= .6 * len(w)


def texts(pages):
    """[(printed page, form, English)] and how many words were left out."""
    out, left, carry = [], 0, None
    for pg in pages:
        lines, i = pg["text"], 0
        while i < len(lines):
            under = []
            j = i + 1
            if is_catawba(lines[i]) and not re.match(r"\d+\. ", lines[i]):
                while j < len(lines) and not is_catawba(lines[j]) and not re.match(r"\^?\d+[. ]|NOTES", lines[j]) and (j == i + 1 or "  " in lines[j] or re.match(r"[a-z(].{0,28}$", lines[j])) and j < i + 4:
                    under.append(lines[j]); j += 1
            if not under or not ("  " in lines[i] or carry):
                i += 1
                continue
            starts = {at for line in under for at, _ in cells(line)}
            C = max((cells(lines[i], a) for a in (False, True)), key=lambda c: sum(at in starts for at, _ in c))
            E = {}
            for line in under:
                for at, t in cells(line):
                    E.setdefault(min((c[0] for c in C), key=lambda c: abs(c - at)) if any(abs(c[0] - at) <= 1 for c in C) else ("loose", at), []).append(t)
            for n, (at, form) in enumerate(C):
                eng = " ".join(E.get(at, []))
                if n == 0 and carry:
                    form, eng, page, carry = carry[0] + form, (carry[1] + " " + eng).strip(), carry[2], None
                else:
                    page = pg["printed_page"]
                if n == len(C) - 1 and re.search(r"-$", form):
                    carry = (form[:-1], eng, page)
                    continue
                form, eng = tidy(form), re.sub(r"\s+", " ", re.sub(r"\(\?\)|[\"”]? ?\((?:said Wolf|he asked|they asked)\.\)|— ", "", eng)).strip(" .,;:!?\"—")
                eng = eng.replace("- ", "-")
                eng = re.sub(r"^\((.*)\)$", r"\1", eng) if eng.count("(") == 1 else eng
                if not form or not re.search("[a-z]", eng.lower()) or eng.strip("'") == form or "—" in form or re.search(r'[!?"]["\s]', form):
                    left += 1
                    continue
                out.append((page, form, eng))
            i = j
    return out, left


def notes(pages):
    """[(printed page, form, English)]: in his notes the word is followed by its meaning in capitals, `dᴀpᴇhwáⁿᵋ RABBIT`."""
    out = []
    for pg in pages:
        body = " ".join(x for x in pg["text"])
        for m in re.finditer(r"(?<![\w-])([^\s,;.()]*[^\s,;.():]) (?:stem )?([A-Z][A-Z'’]+(?:(?: |, )[A-Z][A-Z'’]*)*)(?=[\s;,.)])", body):
            if SIGNS.search(m[1]) and re.search(r"[^\W\d_]{2}", m[1]) and not re.search(r"\d", m[1]):
                out.append((pg["printed_page"], tidy(m[1]), m[2].lower()))
    return out


def build():
    pages = json.loads((D / "speck1913.json").read_text(encoding="utf-8"))["pages"]
    body = [p for p in pages if 321 <= p["printed_page"] <= 330]
    T, left = texts(body)
    seen = {}
    for where, rows in (("text", T), ("note", notes(body))):
        for page, form, eng in rows:
            e = seen.setdefault((form, eng.lower()), {"form": form, "english": eng, "printed_pages": [], "from": where})
            if page not in e["printed_pages"]:
                e["printed_pages"].append(page)
    return {"about": "Words of Speck 1913 with the English he printed under them or in his notes. Speaker: Mrs. Samson Owl. Built by scripts/build_speck1913_words.py from speck1913.json; words whose English doesn't line up are left out.",
            "left_out": left, "words": sorted(seen.values(), key=lambda e: (e["printed_pages"][0], e["from"] == "note"))}


if __name__ == "__main__":
    out = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        ok = (D / "words.json").exists() and (D / "words.json").read_text(encoding="utf-8") == out
        print("words.json is up to date" if ok else "words.json is out of date: run scripts/build_speck1913_words.py")
        raise SystemExit(not ok)
    (D / "words.json").write_text(out, encoding="utf-8")
    d = json.loads(out)
    print(len(d["words"]), "words,", d["left_out"], "left out")
