"""Read Siebert's index cards in full, twice, and file what they say.

    python -m page_reread.cards prepare <run> <pictures> [--sets 6]     # one folder per reader: PROMPT.txt, cards/, out/
    python -m page_reread.cards compare <run> [--old set19.json]        # <run>/differ.txt: every line the two readers don't share
    python -m page_reread.cards collect <run> <set file.json>           # needs <run>/settled.json for every line in differ.txt

Each reader (page-reader agents, one folder each) writes one labelled line per thing on the card, as card_prompt.txt asks. A line both
readers wrote the same is filed as "two_readings". For the rest someone looks at the picture and writes the answer in settled.json:
{"card_0022": {"3": "FORM ᴀkú·ʔbərire· = I think"}}, where 3 is the number in differ.txt; "" drops the line, a last " ?" marks it unsure.
An answer for a line the readers agree on overrides it; "add": ["FORM ..."] files a form that stands only inside a remark (a synonym).
"skip": {"card_0005": "a family tree"} names a card that isn't copied out, such as people's private matters.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata as u
from pathlib import Path

KINDS = ("HEAD", "FORM", "SENT", "OTHER", "NOTE", "WHO")
CATAWBA = ("HEAD", "FORM", "SENT")
INK = re.compile(r"written (over|in|on|below|above|once)|(in|added in|of) (\w+ )?(darker|blue|red|other) ink|overwritten|on one line|bracketed together|squeezed|divider|raised dot|"
                 r"stands? (in|above|below)|joins|has a (dot|red)|is (crossed|scribbled|struck) out|(marked|inserted) (through|above|below)|without a dot|only one dot|is circled|written like|no háček|faint")
PERSON = re.compile(r"((?:\(?(?:plu?|s|sg)\.?\)? *)?\(?[1-3]\)?\.?) +(?=\S)", re.I)
OWN = re.compile(r"\s*\{([^{}]+)\}\s*$")
bare = lambda s: re.sub(r"[^a-z]", "", u.normalize("NFD", s).lower().replace("ı", "i").replace("ᴀ", "a").replace("ə", "a"))


def same(s):
    """The form as compared: spacing, underline habits and look-alike letters don't count, marks do."""
    s = u.normalize("NFD", s.replace("[added]", "").replace("•", "·").replace("ˑ", "·").replace("ǝ", "ə").replace("’", "'"))
    s = re.sub("([\u0300-\u036f]+)", lambda m: "".join(sorted(m[1])), s)
    return re.sub(r"\s+", " ", re.sub(r"\s*[-–—]\s*", "-", s)).strip(" .,;")


def lines(text):
    """[(kind, form, english)] of one reader's file."""
    out = []
    for raw in text.splitlines():
        m = re.match(r"\s*(HEAD|FORM|SENT|OTHER|NOTE|WHO)\b[ :]*(.*)", raw)
        if not m or not m[2].strip():
            continue
        kind, rest = m[1], u.normalize("NFC", m[2].strip())
        if kind == "NOTE" and INK.search(rest):
            kind = "INK"                                     # the reader telling how the card looks, not Siebert's words
        if kind in ("NOTE", "WHO", "INK"):
            out.append((kind, rest, "")); continue
        own = OWN.search(rest)                               # {Bob Harris '46}: who said this one form; carried at the end of the English
        if own:
            rest = OWN.sub("", rest).strip()
        form, _, eng = rest.partition(" =")
        num = PERSON.match(form) if kind == "FORM" else None
        if num:                                              # "1. form = I ..." and "form = 1. I ..." are the same line
            form, eng = form[num.end():], f"{num[1]} {eng.strip()}".strip()
        for f in re.split(r"\s*\.{3,}\s*", form) if kind == "FORM" else [form]:
            out.append((kind, f.strip(), f"{eng.strip()} {own[0].strip()}".strip() if own else eng.strip()))
    return out


def readings(run):
    for one in sorted(Path(run).glob("set*_reader1/out/*.txt")):
        two = Path(str(one).replace("_reader1", "_reader2"))
        yield one.stem, lines(one.read_text(encoding="utf-8")), lines(two.read_text(encoding="utf-8")) if two.exists() else None


def match(a, b):
    """Pair the two readers' lines: same form first, then same letters without marks, then what is left. [(line1, line2, form same, english same)]"""
    a, left, pairs = [x for x in a if x[0] != "INK"], [y for y in b if y[0] != "INK"], {}
    loose = lambda s: re.sub(r"[^a-z0-9]", "", s.replace("[added]", "").lower())
    for test in (lambda x, y: same(x[1]) == same(y[1]) and loose(x[2]) == loose(y[2]), lambda x, y: same(x[1]) == same(y[1]),
                 lambda x, y: bare(x[1]) == bare(y[1]) != "", lambda x, y: x[0] == y[0] and x[2] and loose(x[2]) == loose(y[2]),
                 lambda x, y: x[0] == y[0] and x[0] in ("WHO", "NOTE", "HEAD")):
        for i, x in enumerate(a):
            if i not in pairs:
                y = next((y for y in left if test(x, y)), None)
                if y:
                    pairs[i] = y; left.remove(y)
    out = [(x, pairs.get(i)) for i, x in enumerate(a)] + [(None, y) for y in left]
    return [(x, y, bool(x and y and (same(x[1]) == same(y[1]) if x[0] in CATAWBA + ("OTHER",) else loose(x[1]) == loose(y[1]))),
             bool(x and y and loose(PERSON.sub("", x[2] + " ", 1)) == loose(PERSON.sub("", y[2] + " ", 1)))) for x, y in out]


say = lambda t: f"{t[0]} {t[1]}" + (f" = {t[2]}" if t[2] else "") if t else "(nothing)"


def compare(run, old=None):
    before = {p["page"]: [e["form"] for e in p["entries"]] for p in json.loads(Path(old).read_text())} if old else {}
    out, n, d = [], 0, 0
    for card, a, b in readings(run):
        rows = match(a, b) if b is not None else [(x, None, False, False) for x in a]
        n += len(rows)
        bad = [(i, r) for i, r in enumerate(rows) if not (r[2] and r[3])]
        d += len(bad)
        if bad:
            out.append(f"\n{card}   earlier: {' | '.join(before.get(card, [])) or '(not typed)'}")
            for i, (x, y, f, e) in bad:
                out += [f"  {i} {'english' if f else 'form'}", f"     1 {say(x)}", f"     2 {say(y)}"]
    Path(run, "differ.txt").write_text(f"{n} lines, {d} to settle\n" + "\n".join(out) + "\n", encoding="utf-8")
    return n, d


def collect(run, dest):
    settled = json.loads(Path(run, "settled.json").read_text(encoding="utf-8"))
    skip = settled.pop("skip", {})                           # cards not to copy out, with what they are
    pages, missing = [], []
    for card, a, b in readings(run):
        pg = {"page": card, "what": "card file", "entries": [], "statements": []}
        if card in skip:
            pages.append({"page": card, "what": skip[card], "entries": [], "statements": []}); continue
        plus = settled.get(card, {}).get("add", [])
        rows, who, sents, other = match(a, b) + [(lines(s)[0], lines(s)[0], True, True) for s in plus], [], [], []
        ink = [t[1] for t in a if t[0] == "INK"] or [t[1] for t in b if t[0] == "INK"]
        if ink: pg["ink"] = ink                              # what was written over or added later
        for i, (x, y, f, e) in enumerate(rows):
            t, status = x, "two_readings"
            if f and e and len(y[2]) > len(x[2]):            # the one that also wrote which person it is
                t = y
            ans = settled.get(card, {}).get(str(i))
            if ans is not None or not (f and e):
                if ans is None:
                    missing.append(f"{card} {i}"); continue
                if not ans:
                    continue
                status = "unsure" if ans.endswith(" ?") else "settled"
                t = lines(ans.removesuffix(" ?"))[0]
            kind, form, eng = t
            own = OWN.search(eng)
            eng = OWN.sub("", eng)
            if kind in CATAWBA + ("OTHER",):
                form, eng = re.sub(r"\s*[–—]\s*$", "-", form), re.sub(r"\[struck:[^\]]*\],? ?", "", eng)
            form = form.replace("[added]", "").strip(); eng = eng.replace("[added]", "").strip()
            if kind in CATAWBA and "[struck" in form:
                pg.setdefault("struck", []).append(form)
                form = " ".join(re.sub(r"\[struck:(?:[^\[\]]|\[[^\[\]]*\])*\]", "", form).split())     # a letter crossed out: the rest of the word stands
                if not form: continue
            if kind == "FORM" and re.fullmatch(r"[\W\d]*(plu?|s|sg)?[\W\d]*(I|thou|you|ye|he|she|it|we|they)?[\W\d]*", eng, re.I):
                pg.setdefault("verb_forms", []).append({"form": form, "person": eng, "status": status,
                                                        **({"speaker": own[1]} if own else {})}); continue      # no meaning of its own
            row = {"form": form, "gloss": eng, "language": "Catawba", "status": status}
            if own and kind in CATAWBA: row["speaker"] = own[1]
            if kind == "WHO": who.append(form)
            elif kind in ("NOTE", "INK"): pg["statements"].append({"text": form, "struck": form.startswith("[struck") and form.endswith("]")})
            elif kind == "OTHER":
                src, c, f2 = form.partition(":")
                other.append({**row, "form": f2.strip() if c else form, "language": "copied", "source": src.strip() if c else ""})
            else: (sents if kind == "SENT" else pg["entries"]).append(row)
        speaker = "; ".join(who)
        if who: pg["speakers"] = who
        for r in pg["entries"] + sents:
            r["speaker_of"] = "form" if r.get("speaker") else "card"        # named beside this form, or only at the card's edge
            r.setdefault("speaker", speaker)
        if sents: pg["sentences"] = sents
        if other: pg["copied"] = other
        if not rows: pg["what"] = "blank card"
        pages.append(pg)
    if missing:
        sys.exit(f"{len(missing)} lines have no answer in settled.json: {', '.join(missing[:20])}")
    Path(dest).write_text(json.dumps(pages, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return pages


def prepare(run, pictures, sets=6):
    from PIL import Image
    P = sorted(Path(pictures).glob("*.jpg"))
    n = -(-len(P) // sets)
    for r in (1, 2):
        for s in range(sets):
            d = Path(run, f"set{s + 1:02d}_reader{r}")
            (d / "cards").mkdir(parents=True); (d / "out").mkdir()
            (d / "PROMPT.txt").write_text(Path(__file__).with_name("card_prompt.txt").read_text(encoding="utf-8"), encoding="utf-8")
            for p in P[s * n:(s + 1) * n]:
                im = Image.open(p).convert("RGB"); im.thumbnail((1500, 1500)); im.save(d / "cards" / f"card_{p.stem}.jpg", quality=90)


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, v=None: a[a.index(k) + 1] if k in a else v
    if a[0] == "prepare": prepare(a[1], a[2], int(opt("--sets", 6)))
    elif a[0] == "compare": print("%d lines, %d to settle" % compare(a[1], opt("--old")))
    elif a[0] == "collect": print(len(collect(a[1], a[2])), "cards filed")
