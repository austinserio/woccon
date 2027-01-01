"""Read Taukchiray's handwritten Catawba dictionary in full, twice. The steps are those of cards.py; the page layout differs.
A form with no English of its own means what the page's heading says.

    python -m page_reread.dictionary prepare <run> <archive folder> [--pages 01_002,09_006] [--folders 1,2]  # one folder per reader and dictionary folder
    python -m page_reread.dictionary status <run>
    python -m page_reread.dictionary words <collected.json> <words.json> <staging folder> [name=<reading folder> ...]   one record a word, and who else has it
    python -m page_reread.dictionary compare <run>            # <run>/differ.txt: every line the two readers don't share
    python -m page_reread.dictionary judge <run> <NN,NN>      # judgeNN/: what a third reader settles for folder NN, answered in ANSWERS.txt
    python -m page_reread.dictionary judged <run>             # those answers into settled.json
    python -m page_reread.dictionary collect <run> <file.json>  # needs <run>/settled.json for every line in differ.txt

Pages are named <folder>_<page>, 01 to 40. In settled.json: {"01_002": {"3": "FORM across | hi·a′k | heeAK"}}; "" drops the line, a last " ?" marks it unsure.
"""
from __future__ import annotations

import json
import random
import re
import shutil
import sys
import unicodedata as u
from difflib import SequenceMatcher
from pathlib import Path

LABEL = re.compile(r"\s*(HEAD|SRC|FORM|PARTS|SEE|WOCCON|NOTE|RED)\b[ :]*(.*)")
FIRST = 496363                                               # the library's number for folder 1
ALIKE = str.maketrans({"`": "\u0300", "ˑ": "·", "•": "·", "ǝ": "ə", "α": "ɑ", "´": "′", "ˊ": "′", "'": "’", "ʼ": "’", "ʾ": "’", "ʿ": "‘", "ǃ": "!", "“": '"', "”": '"', "–": "-", "—": "-"})


def same(s):
    """A Catawba form as compared: spacing, look-alike characters and a tick over or just after its vowel don't count, other marks do."""
    s = re.sub("([\u0300\u0302-\u036f]*)\u0301([\u0300\u0302-\u036f]*)", r"\1\2′", u.normalize("NFD", s))
    s = re.sub(r"(?<=[^\W\d_])([·′’!]*)[?ˀ](?!\))", r"\1ʔ", s).replace("·′", "′·")      # the raised question mark typed as a plain one; a tick standing over the dot
    s = re.sub("([\u0300-\u036f]+)", lambda m: "".join(sorted(m[1])), u.normalize("NFD", s.translate(ALIKE)))
    return re.sub(r"\s+", " ", re.sub(r"\s*([-•*])\s*", r"\1", s.replace(" / ", " "))).strip(" .,;")


words = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())        # English as compared: letters only
bare = lambda s: re.sub(r"[^a-z]", "", u.normalize("NFD", s).lower().replace("ɑ", "a").replace("ə", "e"))


def lines(text):
    """[(label, [column, ...])] of one page."""
    out = []
    for raw in text.splitlines():
        m = LABEL.match(raw)
        if m:
            cols = [c.strip() for c in u.normalize("NFC", m[2]).split("|")] if m[1] == "FORM" else [u.normalize("NFC", m[2]).strip()]
            if m[1] == "RED" and re.fullmatch(r"\[.*\]|\(.*no (words|text)\)|\W*", m[2].strip()): continue      # a scribble the reader described
            out.append((m[1], (cols + ["", ""])[:3] if m[1] == "FORM" else cols))
        elif raw.strip() and out and raw.strip() != "[blank]":
            out[-1][1][-1] += " / " + raw.strip()            # a row the reader put on a line of its own
    return out


def key(line):
    k, c = line
    if k == "FORM": return k, words(c[0]), same(c[1]), same(c[2])
    if k == "PARTS": return k, tuple(tuple(same(x).strip("’!′· ") for x in p.split("=", 1)) for p in c[0].split(";") if p.strip())
    return ("NOTE" if k in ("NOTE", "SEE", "RED", "WOCCON", "HEAD") else k), words(c[0])


def pair(a, b):
    """The two readers' lines side by side, in page order: [(line1 or None, line2 or None, same?)]"""
    ka, kb, loose, taken = [key(x) for x in a], [key(x) for x in b], {}, set()
    for x in range(len(a)):                                  # a remark both have, wherever on the page each put it
        if a[x][0] not in ("FORM", "PARTS", "SRC"):
            y = next((y for y in range(len(b)) if y not in taken and kb[y] == ka[x]), None)
            if y is not None: loose[x] = y; taken.add(y)
    ia, ib = [x for x in range(len(a)) if x not in loose], [y for y in range(len(b)) if y not in taken]
    out = []                                                 # (place in a, line of a, line of b)
    for op, i, i2, j, j2 in SequenceMatcher(None, [ka[x] for x in ia], [kb[y] for y in ib], autojunk=False).get_opcodes():
        xs, left = ia[i:i2], ib[j:j2]
        if op == "equal":
            out += zip(xs, xs, left); continue
        even = dict(zip(xs, left)) if len(xs) == len(left) else {}
        for x in xs:                                         # the same letters, else the same kind of line, else alone
            near = lambda y: (a[x][0] == b[y][0]) and (bare("".join(a[x][1][1:])) == bare("".join(b[y][1][1:])) != "" if a[x][0] == "FORM"
                                                       else SequenceMatcher(None, words(a[x][1][0]), words(b[y][1][0])).ratio() > .6)
            y = next((y for y in left if ka[x] == kb[y]), None)
            if y is None: y = next((y for y in left if near(y)), None)
            if y is None and even.get(x) in left and a[x][0] == b[even[x]][0]: y = even[x]
            if y is not None: left.remove(y)
            out.append((x, x, y))
        out += [(xs[-1] if xs else (ia[i - 1] if i else -1), None, y) for y in left]
    out = sorted(out + [(x, x, y) for x, y in loose.items()], key=lambda t: t[0])
    return [(None if x is None else a[x], None if y is None else b[y], None not in (x, y) and ka[x] == kb[y]) for _, x, y in out]


say = lambda t: f"{t[0]} {' | '.join(t[1])}" if t else "(nothing)"


def readings(run):
    for one in sorted(Path(run).glob("*_reader1/out/*.txt")):
        two = Path(str(one).replace("_reader1", "_reader2"))
        if two.exists():
            yield one.stem, lines(one.read_text(encoding="utf-8")), lines(two.read_text(encoding="utf-8"))


def prepare(run, archive, only=None, folders=range(1, 41)):
    from PIL import Image, ImageOps
    for folder in folders:
        for n, p in enumerate(sorted(Path(archive, f"node_{FIRST + folder - 1}").glob("*.jpg")), 1):
            name = f"{folder:02d}_{n:03d}"
            if only and name not in only:
                continue
            im = None
            for r in (1, 2):
                d = Path(run, f"{'pilot' if only else f'folder{folder:02d}'}_reader{r}")
                (d / "out").mkdir(parents=True, exist_ok=True); (d / "pages").mkdir(exist_ok=True)
                (d / "PROMPT.txt").write_text(Path(__file__).with_name("dictionary_prompt.txt").read_text(encoding="utf-8"), encoding="utf-8")
                if (d / "pages" / f"{name}.jpg").exists():
                    continue
                if im is None:                               # the white around the writing is cut away
                    im = Image.open(p).convert("RGB"); w, h = im.size
                    ink = ImageOps.invert(im.convert("L").crop((int(w * .04), int(h * .075), int(w * .96), int(h * .98)))).point(lambda v: 255 * (v > 90)).resize((w // 12, h // 12))
                    x0, y0, x1, y1 = ink.point(lambda v: 255 * (v > 60)).getbbox() or (0, 0, *ink.size)
                    sx, sy = w * .92 / ink.width, h * .905 / ink.height
                    im = im.crop((max(0, int(w * .04 + x0 * sx) - 60), max(0, int(h * .075 + y0 * sy) - 60), min(w, int(w * .04 + x1 * sx) + 60), min(h, int(h * .075 + y1 * sy) + 60)))
                    im.thumbnail((1500, 1900))
                im.save(d / "pages" / f"{name}.jpg", quality=90)


def status(run):
    for d in sorted(Path(run).glob("*_reader?")):
        a, b = len(list((d / "pages").glob("*.jpg"))), len(list((d / "out").glob("*.txt")))
        print(f"{d.name} {b}/{a}" + ("" if a == b else "  <- not finished"))


def load(run):
    p = Path(run, "settled.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def answer(done, page, i, x, y):
    """The settled line, or None. Many sheets are photocopies: under "*" one answer covers the same pair of readings wherever it comes."""
    return done.get(page, {}).get(str(i), done.get("*", {}).get(f"{say(x)} ¦ {say(y)}"))


def open_pairs(run):
    """{(line1, line2): [page, ...]} still without an answer, and the number of lines in all."""
    done, out, n = load(run), {}, 0
    for page, a, b in readings(run):
        for i, (x, y, ok) in enumerate(pair(a, b)):
            n += 1
            if not ok and answer(done, page, i, x, y) is None:
                out.setdefault((say(x), say(y)), []).append(page)
    return out, n


def compare(run):
    out, n = open_pairs(run)
    text = [f"\n{' '.join(pages)}\n     1 {x}\n     2 {y}" for (x, y), pages in out.items()]
    d = sum(map(len, out.values()))
    Path(run, "differ.txt").write_text(f"{n} lines, {d} to settle, {len(out)} of them different\n" + "\n".join(text) + "\n", encoding="utf-8")
    return n, d, len(out)


def judge(run, folder):
    """A folder for a third reader: the pages with open differences and, for each, the two readings in random order."""
    out, _ = open_pairs(run)
    out = [(k, v) for k, v in out.items() if v[0][:2] in folder.split(",")]
    folder = folder.replace(",", "_"); d = Path(run, f"judge{folder}"); (d / "pages").mkdir(parents=True, exist_ok=True)
    rnd, ask, keyed = random.Random(folder), [], {}
    for n, ((x, y), pages) in enumerate(out, 1):
        two = [x, y]; rnd.shuffle(two)
        keyed[n] = {"pair": f"{x} ¦ {y}", "pages": pages}
        ask.append(f"{n}. page {pages[0]}\n   A  {two[0]}\n   B  {two[1]}")
        for q in pages[:1]: shutil.copy(Path(run, f"folder{q[:2]}_reader1", "pages", f"{q}.jpg"), d / "pages")
    (d / "ASK.txt").write_text("\n".join(ask) + "\n", encoding="utf-8")
    (d / "keyed.json").write_text(json.dumps(keyed, ensure_ascii=False, indent=1), encoding="utf-8")
    here = Path(__file__).parent
    (d / "PROMPT.txt").write_text((here / "dictionary_judge.txt").read_text(encoding="utf-8") + "\n\nTHE RULES THE TWO READERS HAD\n" + (here / "dictionary_prompt.txt").read_text(encoding="utf-8").split("\nHOW TO WORK")[0], encoding="utf-8")
    return len(out)


def judged(run):
    """Take the third reader's answers (judgeNN/ANSWERS.txt: "7. FORM ... | ... | ...") into settled.json."""
    done, n = load(run), 0
    for f in sorted(Path(run).glob("judge*/ANSWERS.txt")):
        keyed = json.loads(f.with_name("keyed.json").read_text(encoding="utf-8"))
        for m in re.finditer(r"^(\d+)\.[ \t]*(.*)$", f.read_text(encoding="utf-8"), re.M):
            ans = m[2].strip()
            if ans.removesuffix(" ?") == "(nothing)": ans = "(nothing)"
            if ans != "(nothing)" and not LABEL.match(ans): sys.exit(f"{f}: line {m[1]} has no label: {ans}")
            done.setdefault("*", {})[keyed.pop(m[1])["pair"]] = ans if ans != "(nothing)" and lines(ans) else ""; n += 1
        if keyed: print(f"{f.parent.name}: no answer for {', '.join(keyed)}")
    Path(run, "settled.json").write_text(json.dumps(done, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return n


def credit(src):
    """'All from Speck, 1913- / 1944; continued—' -> 'Speck, 1913-1944'"""
    s = re.sub(r"(\d)\s*-\s*(\d)", r"\1-\2", src.replace(" / ", " "))
    s = re.sub(r"[;,]?\s*\(?(all )?continued\)?\W*$", "", re.sub(r"^all from ", "", s, flags=re.I), flags=re.I)
    s = re.sub(r"(1[789])(\d\d)-['’‘](\d\d)\b", r"\1\2-\g<1>\3", s)
    return s.strip(" :;,")


PEOPLE = {"Speck": "speck", "Swanton": "swanton", "Gatschet": "gats?chet", "Miller": "miller", "Lieber": "lieber", "Siebert": "siebert", "Pickens": "pickens", "Mills": "mills",
          "Barton": "barton", "Bartram": "bartram", "Adair": "adair", "Harrington": "harrington", "De Brahm": "brahm", "Scaife": "scaife", "Pearson": "pearson",
          "Red Thunder Cloud": "thunder", "Gilbert Blue": "blue", "Foxx Ayers": "ayers", "Nola Campbell": "campbell"}
YEARS = {"1881": "Gatschet", "1835": "Miller", "1856": "Lieber", "1913": "Speck", "1921": "Speck", "1941": "Siebert", "1918": "Swanton", "1798": "Barton", "1826": "Mills"}


def who(collector):
    """The collector's name alone. A heading with only a year stands for the collector he gives that year everywhere else; "" when the sheet names nobody."""
    s = re.sub(r"\(.*?(plagiarized|translat).*?\)", "", collector)
    names = [n for n, pat in PEOPLE.items() if re.search(pat, s, re.I)]
    year = re.search(r"\b1[789]\d\d\b", s)
    return " & ".join(names) or (YEARS.get(year[0], "") if year else "")


MARK = re.compile(r"\s*([•*#▲†‡])(?=\s|$)")


def footnotes(pg):
    """Takes his footnote marks (• * # ▲) off the forms, respellings and English of a page and puts what each one points to in "footnotes".
    A mark with no footnote on the page stays, since it may be part of the word."""
    said = [n for n in [n for e in pg["entries"] for n in e.get("notes", [])] + pg.get("see", []) + pg.get("notes", [])]
    for e in pg["entries"]:
        for k in ("form", "respelling", "english"):
            for m in MARK.findall(e[k]):
                found = [(n.strip()[1:].removesuffix(")") if n.strip().startswith("(") else n).strip()[1:].strip() for n in said if n.strip("( ").startswith(m)]
                if found:
                    e[k] = re.sub(rf"\s*{re.escape(m)}(?=\s|$)", "", e[k])
                    e.setdefault("footnotes", []).extend(n for n in found if n not in e.get("footnotes", []))
    return pg


def collect(run, dest):
    """One record a page. Every form carries its English (the last one written above it), its collector and the named parts of the word."""
    settled = load(run)
    pages, missing = [], []
    for page, a, b in readings(run):
        pg = {"page": page, "heading": "", "entries": []}
        src = eng = ""
        for i, (x, y, ok) in enumerate(pair(a, b)):
            ans = None if ok and not settled.get(page) else answer(settled, page, i, x, y)
            if ans is None and not ok:
                missing.append(f"{page} {i}"); continue
            if ans == "":
                continue
            t, how = (x, "two_readings") if ans is None else (lines(ans.removesuffix(" ?"))[0], "unsure" if ans.endswith(" ?") else "settled")
            kind, c = t
            text = c[0].replace(" / ", " ")
            if kind == "HEAD": pg["heading"] = f"{pg['heading']} {text}".strip()
            elif kind == "SRC": src, eng = (src if text.strip() == '"' else credit(text)), ""
            elif kind == "FORM":
                eng = text or eng
                e = {"english": eng.strip(" ,"), "form": c[1], "respelling": c[2], "collector": src, "who": who(src), "status": how}
                if set("īîĪÎ") & set(u.normalize("NFC", c[1])): e["unclear"] = "mark over i: he often writes the dot as a dash, so it may be only a dot"
                if key(x or t)[2:] == key(y or t)[2:] and x and y and x[1][1:] != y[1][1:] and ans is None: e["tick"] = "over or after its vowel"
                pg["entries"].append(e)
            elif kind == "PARTS" and pg["entries"]:
                pg["entries"][-1].setdefault("parts", []).extend([z.strip() for z in q.split("=", 1)] for q in text.split(";") if "=" in q)
            elif kind == "NOTE" and pg["entries"] and not re.fullmatch(r"\W*continued\W*", text, re.I):
                pg["entries"][-1].setdefault("notes", []).append(text)
            elif text:
                pg.setdefault({"SEE": "see", "WOCCON": "woccon", "RED": "red"}.get(kind, "notes"), []).append(text)
        pages.append(footnotes(pg))
    if missing:
        sys.exit(f"{len(missing)} lines have no answer in settled.json: {', '.join(missing[:20])}")
    Path(dest).write_text(json.dumps(pages, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return pages


def merged(pages):
    """Many sheets are photocopies or revisions of others: one record for each form from the same collector, with every page that shows it."""
    out = {}
    for pg in pages:
        for e in pg["entries"]:
            w = out.setdefault((key(("FORM", ["", e["form"], ""]))[2], e["who"] or e["collector"].lower()),
                               {"form": e["form"], "who": e["who"], "collector": e["collector"], "english": [], "respellings": [], "parts": [], "headings": [], "pages": [], "status": e["status"]})
            for k, v in (("english", e["english"]), ("respellings", e["respelling"]), ("headings", pg["heading"]), ("pages", pg["page"])):
                if v and v not in w[k]: w[k].append(v)
            w["parts"] += [q for q in e.get("parts", []) if q not in w["parts"]]
            if "footnotes" in e: w["footnotes"] = list(dict.fromkeys(w.get("footnotes", []) + e["footnotes"]))
            if e["status"] == "unsure": w["status"] = "unsure"
            if "unclear" in e: w["unclear"] = e["unclear"]
    return list(out.values())


FOLD = str.maketrans({"ə": "e", "ᴇ": "e", "ɛ": "e", "ɑ": "a", "ᴀ": "a", "ʌ": "a", "ɔ": "o", "č": "tc", "š": "c", "ⁿ": "n"})


def plain(form):
    """Letters only, for finding the same word in another source. Two words that differ in a mark come out alike, so this shows where to look, not that they agree."""
    s = u.normalize("NFD", u.normalize("NFC", form.lower()).translate(FOLD))
    return re.sub(r"[^a-z]", "", s)


def held(words, staging, readings=()):
    """Adds "held": the sources of ours that already have the word. staging: folder of *.json with catawba_entries; readings: {name: folder}, whose text files
    (out/*.txt) or collected *.json are searched for each word of the form."""
    seen, text = {}, {}
    for f in sorted(Path(staging).glob("*.json")):
        name = re.sub(r"^(Catawba Language_)+|\.pdf|\.json", "", f.name)
        rows = json.loads(f.read_text(encoding="utf-8")).get("catawba_entries", [])
        seen[name] = {plain(q) for r in rows for q in [r.get("catawba") or "", *re.split(r"[;,/=]| or ", r.get("catawba") or "")]}
        text[name] = " ".join(plain(r.get("source_excerpt") or "") for r in rows)
    for name, folder in dict(readings).items():
        seen[name] = {plain(q) for f in Path(folder).rglob("out/*.txt") for q in f.read_text(encoding="utf-8").split()}
        for f in Path(folder).rglob("set*.json"):
            seen[name] |= {plain(q) for v in re.findall(r'"form": "((?:[^"\\\\]|\\\\.)*)"', f.read_text(encoding="utf-8")) for q in [v, *v.split()]}
    for w in words:
        k, parts = plain(w["form"]), [plain(q) for q in w["form"].split()]
        w["held"] = [n for n, s in seen.items() if k and (k in s or len(k) > 5 and k in text.get(n, "") or n in dict(readings) and len(parts) > 1 and all(q in s for q in parts))]
    return words


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    if a[0] == "prepare": prepare(a[1], a[2], set(opt("--pages").split(",")) if opt("--pages") else None,
                                 [int(x) for x in opt("--folders").split(",")] if opt("--folders") else range(1, 41))
    elif a[0] == "status": status(a[1])
    elif a[0] == "compare": print("%d lines, %d to settle, %d of them different" % compare(a[1]))
    elif a[0] == "judge": print(judge(a[1], a[2]), "to settle")
    elif a[0] == "judged": print(judged(a[1]), "answers taken")
    elif a[0] == "words":
        ws = held(merged(json.loads(Path(a[1]).read_text(encoding="utf-8"))), a[3], dict(x.split("=", 1) for x in a[4:]))
        Path(a[2]).write_text(json.dumps(ws, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(len(ws), "words,", sum(not w["held"] for w in ws), "in none of our sources")
    elif a[0] == "collect":
        got = collect(a[1], a[2]); print(len(got), "pages,", sum(len(p["entries"]) for p in got), "forms,", len(merged(got)), "once copies are merged")
