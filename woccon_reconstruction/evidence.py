"""Everything held that bears on a meaning, on one page, always in the same order. No AI: the same question gives the same page.

    python -m woccon_reconstruction.evidence "mother's brother" --also uncle
    python -m woccon_reconstruction.evidence brother --form yenrauhe

Order (rule from review, Dec 29, 2026: Woccon first, for order and endings as well as sounds):
  1 recorded   Lawson and the community lists
  2 patterns   the approved rules on order, endings and compounds, and every Lawson word built from pieces, whatever it means
  3 catawba    every recorded form with that meaning, with its source, page, date and dialect; words that may be borrowed; whose change each
               sound change is (catawba_history.json); then forms whose meaning may have shifted, as leads only
  4 siouan     the Comparative Siouan Dictionary and the older forms scholars give
  5 sounds     words that sound like the forms found (or like --form), with how many others are as close, so luck shows
  6 gaps       what was searched and gave nothing, and what hasn't been read

It gathers. It doesn't choose, rank by likelihood or make a word. Words in the locked test are never shown, only counted.
`must_answer(meaning)` lists what a suggested word has to use or give a reason for leaving out (see word_case.check).
"""
from __future__ import annotations

import argparse
import difflib
import csv
import functools
import json
import re
import unicodedata as u
from pathlib import Path

from woccon_reconstruction import rule_base

ROOT = Path(__file__).resolve().parents[1]
LANG = ROOT / "woccon_language"
CSD = ROOT / "data/csd_2015/cldf"
NOTES = ROOT / "data/page_reread/siebert_notes_20261229/collected"      # one file per set; not cleared for a public repository, see data/README.md
DICTIONARY = ROOT / "data/page_reread/taukchiray_20261230/collected/words.json"      # Taukchiray's Catawba dictionary, a compilation: each word names who wrote it down
SPECK1913 = ROOT / "data/page_reread/speck1913_20261230/collected/words.json"
SWANTON1918 = ROOT / "data/page_reread/swanton1918_20261231/collected/words.json"
FIRSTHAND = {"Speck": ("speck",), "Gatschet": ("gatschet",), "Lieber": ("lieber",), "Mills": ("mills",), "Barton": ("barton",), "Miller": ("gallatin",), "Siebert": ("siebert", "voorhis"), "Swanton": ("swanton",)}   # the same person's words, as we hold them already
STAGED = {"PlaceNamesOfCofitachequi": "rudes2004", "CatawbaAndNeighboringGroups": "rudes_blumer_may2004", "PreColumbianLinks": "rudes2004links",
          "Speck-CatawbaTexts": "speck1934", "Speck-CatawbaReligiousBeliefs": "speck1939", "Gatschet": "gatschet1900", "Lieber": "lieber1858", "Matthews": "matthews1967", "Gallatin": "gallatin1836",
          "PartII": "siebert1945b", "PartI": "siebert1945a", "Dutta": "dutta_kaufman2020", "Mills": "mills1826", "Barton": "barton1798", "Grimm": "grimm1987", "Aubin": "aubin2005", "Shea": "shea1984"}
SCAN_TO_PRINT = {"gatschet1900": 525, "lieber1858": -6, "matthews1967": 5, "shea1984": -7, "siebert1945a": 98, "siebert1945b": 209, "speck1934": 0}      # printed page = place in the PDF + this
SMALL = set("a an the of to in on at or and is it i you he she my your his her their our its s for with".split())
PROTO = {"psi": "Proto-Siouan", "pmv": "Mississippi Valley", "pse": "Southeastern", "pch": "Crow-Hidatsa", "pdh": "Dhegiha", "pda": "Dakota", "pwc": "Hoocąk-Chiwere", "pma": "Mandan"}
MADE = "made by the community, Rebecca Fecher"
read = lambda p: json.loads(p.read_text(encoding="utf-8"))
bare = lambda s: "".join(c for c in u.normalize("NFD", s.lower()) if c.isalpha())


def _stem(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def printed_page(key, entry):
    """The page number printed in the source. A check against the page image records the place in the PDF, which differs in some sources."""
    scan = (entry.get("verification") or {}).get("page")
    if key in SCAN_TO_PRINT and scan:
        return int(scan) + SCAN_TO_PRINT[key]
    return entry.get("source_page") or scan


@functools.lru_cache(None)
def _terms(text):
    return tuple(t for t in (_stem(w) for w in re.findall(r"[a-z]+", re.sub(r"[’']s\b", "", text.lower()))) if t not in SMALL)


def terms(text):
    return list(_terms(text or ""))


def related(meaning):
    """Meanings listed beside any of its words in related_meanings.json."""
    t, out = set(terms(meaning)), []
    for g in read(LANG / "related_meanings.json")["groups"].values():
        if t & {_stem(x.lower()) for x in g}:
            out += [x.lower() for x in g if _stem(x.lower()) not in t and x.lower() not in out]
    return out


def _near(gloss, want):
    """2: the gloss is this meaning. 1: every word of it is in the gloss. 0: no."""
    g = terms(gloss)
    return 0 if not want or not set(want) <= set(g) else 2 if set(g) == set(want) or want in [terms(x) for x in re.split(r"[,;/(]", gloss)] else 1


@functools.lru_cache(None)
def _known():
    return {w for r in catawba() for w in terms(r[1])} | {w for g, _ in siouan().values() for w in terms(g)}


@functools.lru_cache(None)
def _halves(word):
    """'firewood' is fire + wood: an English word made of two that the records also use. () if it isn't."""
    return next(((word[:i], word[i:]) for i in range(3, len(word) - 2) if {word[:i], word[i:]} <= _known()), ())


@functools.lru_cache(None)
def _listed():
    """[(entry number, meanings)] for Siouan dictionary entries that give one set of related words two or more meanings."""
    cut = lambda g: [terms(x) for x in re.split(r"[,;/>]", re.sub(r"\(.*?\)", "", g))]
    return [(n, [m for m in cut(g) if 0 < len(m) < 3]) for n, (g, _) in sorted(siouan().items()) if re.search("[,;/>]", g)]


def shifted(meaning):
    """[(words of another meaning, why it was looked up)]: where a related word may be if its meaning moved. Each link comes from a
    general source that knows nothing of the word asked about. A link is a place to look, never evidence."""
    want, out = terms(meaning), []
    for n, ms in _listed():
        if want in ms:
            out += [(m, f"listed with ‘{' '.join(want)}’ in csd2015 entry {n}") for m in ms if m != want]
    if len(want) == 1:
        tie = read(LANG / "english_links.json")["words"].get(want[0], {})
        out += [([w], f"WordNet: a synonym of ‘{want[0]}’") for w in tie.get("same", [])]
        out += [([w], f"WordNet: ‘{w}’ and ‘{want[0]}’ are each used to define the other") for w in tie.get("each_defines_other", [])]
        out += [([w], f"English ‘{want[0]}’ is {w} + the rest") for w in _halves(want[0])]
    return out


# ---- the sources
@functools.lru_cache(None)
def locked():
    p = ROOT / "data/lawson_holdout_split.json"
    ids = set(read(p)["test_ids"]) if p.exists() else set()
    sets = [s for s in _sets() if s["id"] in ids]
    return ids, {bare(s["lawson_form"]) for s in sets}, {tuple(terms(s["gloss"])) for s in sets}, [(bare(s["lawson_form"]), tuple(terms(s["gloss"]))) for s in sets]


def _alike(a, b, least):
    return difflib.SequenceMatcher(None, a, b).ratio() >= least


@functools.lru_cache(None)
def hidden(form, gloss):
    """Is this a word held back for the test, under any spelling? By its meaning, by the held-back word being inside it, by a near
    spelling with a near meaning (Rummaen, Rummaer), or by being its first half with part of its meaning."""
    f, parts = bare(form), [gloss, *re.split(r"[,;/(]", gloss)]
    g = [tuple(terms(x)) for x in parts]
    if any(x and x in locked()[2] for x in g) or any(f == b or (len(b) > 3 and b in f) for b in locked()[1]):
        return True
    for b, m in locked()[3]:
        if len(f) > 3 and _alike(f, b, .8) and any(x and _alike(" ".join(x), " ".join(m), .8) for x in g):
            return True
        if len(f) > 5 and b.startswith(f) and any(x and set(x) <= set(m) for x in g):
            return True
    return False


@functools.lru_cache(None)
def slips():
    """{plain spelling: the 1709 word} where Rudes quotes Lawson with letters the 1709 page doesn't have (lawson_print.json)."""
    p = LANG / "lawson_print.json"      # not in the public copy
    return {bare(s["rudes"]): s["printed"] for s in read(p)["rudes_slips"]} if p.exists() else {}


@functools.lru_cache(None)
def _sets():
    """Rudes's and Carter's word sets, with Lawson's own word where Rudes miscopied it."""
    sets = read(LANG / "cognate_sets/rudes_carter_seed.json")["sets"]
    return [{**s, "lawson_form": slips().get(bare(s.get("lawson_form") or ""), s.get("lawson_form"))} for s in sets]


@functools.lru_cache(None)
def woccon():
    """[(form, meaning, who)] from Lawson and the community lists, once each, locked words left out."""
    # ew_link_ rows join a community word to Catawba (Hehunahun, owl): Lawson never wrote them down.
    lawson = {bare(s["lawson_form"]) for s in _sets() if s.get("lawson_form") and not s["id"].startswith("ew_link_")} | {bare(e["woccon"]) for e in read(LANG / "dictionary.json")["lexicon"] if e.get("woccon")}
    rows = [(slips().get(bare(e.get("woccon") or ""), (e.get("woccon") or "").strip()), (e.get("english") or "").strip()) for e in read(LANG / "dictionary_unified.json")["lexicon"]]
    gone, out = {bare(f) for f, g in rows if f and g and hidden(f, g)}, {}      # hidden under one meaning, hidden under all
    for f, g in rows:
        if f and g and bare(f) not in gone:
            out.setdefault((bare(f), g.lower()), (f, g, "Lawson" if bare(f) in lawson else "community list"))
    return sorted(out.values(), key=lambda r: (r[2] != "Lawson", r[1].lower(), r[0]))


@functools.lru_cache(None)
def built():
    """Every Lawson word a scholar takes apart, whatever it means. This is where 'hat' = hair + its skin is."""
    return [{"id": bare(w["lawson"]), **w} for w in read(LANG / "word_parts.json")["words"] if len(w["parts"]) > 1 and not hidden(w["lawson"], w["gloss"])]


@functools.lru_cache(None)
def community():
    """Words the community has made (community_words.json), each taken apart, held-back words left out. They show how new words are
    built today. They are never evidence of what Woccon speakers said in 1709."""
    out = [w for w in read(LANG / "community_words.json")["words"] if not hidden(w["woccon"], w["english"]) and not any(hidden(p["form"], p["means"]) for p in w["parts"])]
    return [{"id": bare(w["woccon"]), **w} for w in out]


@functools.lru_cache(None)
def made():
    """Those of them that Lawson and the community lists don't have with that meaning, as rows like woccon()'s."""
    have = {(bare(f), t) for f, g, _ in woccon() for t in terms(g)}
    return [(w["woccon"], w["english"], MADE) for w in community() if not all((w["id"], t) in have for t in terms(w["english"]))]


@functools.lru_cache(None)
def named_parts():
    """Every Woccon word part with a name (part_inventory.json), and the words that show it."""
    return [x for x in read(LANG / "part_inventory.json")["parts"] if not hidden("", x["means"])]


@functools.lru_cache(None)
def notes():
    """Siebert's handwritten notes, cards and pencil corrections, one object per picture: entries, statements, sentences, sets of related words."""
    return [pg for f in sorted(NOTES.glob("set*.json")) for pg in read(f)] if NOTES.exists() else []


def note_cite(pg):
    """(source, place) of one of those pictures: a card by its number, the Vocabulary Notes by picture, Voorhis's paper by printed page."""
    kind, _, n = pg["page"].partition("_")
    if kind == "card":
        return "siebert_cards", str(int(n))
    if kind == "n507923":
        return "siebert_notes", str(int(n[1:]))
    if kind == "n507935":
        return "voorhis1984", pg["printed_page"]
    return "siebert_ling_notes", pg["page"]


def remarks(want, limit=12):
    """What Siebert says about it in his own notes: [(source and page, text)]. Statements first, then sets of related words."""
    held = lambda t: any(len(bare(w)) > 3 and any(b in bare(w) or _alike(bare(w), b, .85) for b in locked()[1] if len(b) > 3) for w in t.split())
    hit = lambda t: any(set(w) <= set(terms(t)) for w in want) and not held(t)
    out = [(":".join(note_cite(pg)), x["text"]) for pg in notes() for x in pg.get("statements", []) if not x.get("struck") and hit(x["text"] + " " + " ".join(x.get("examples", [])))]
    out += [(":".join(note_cite(pg)), f"‘{x['meaning']}’: " + "; ".join(f"{k} {v}" for k, v in x["forms"].items()) + (f" ({x['note']})" if x.get("note") else ""))
            for pg in notes() for x in pg.get("sets", []) if hit(x.get("meaning") or "") and not any(hidden(v, x["meaning"]) for k, v in x["forms"].items() if k.startswith("Woccon"))]
    return out[:limit]


@functools.lru_cache(None)
def catawba():
    out = []
    for f in sorted((LANG / "catawba_staging").glob("*.json")):
        key = next((v for k, v in STAGED.items() if k in f.name), f.stem)
        for e in read(f).get("catawba_entries") or []:
            if e.get("catawba") and e.get("english"):
                v = e.get("verification") or {}
                if v.get("status") in ("not_a_catawba_word", "rejected"):
                    continue
                out.append((e["catawba"], e["english"], key, printed_page(key, e), v.get("status") in ("verified", "reviewed")))
    for w in read(LANG / "suggested_words.json")["words"]:          # forms read off pages and cards while working out a word
        for r in w["records"]:
            if r.get("language", "Catawba") == "Catawba" and r.get("cite"):
                key, _, page = r["cite"][0].partition(":")
                if key == "taukchiray_dict":      # already here from the dictionary itself, with its collector named
                    continue
                out.append((r["form"], r["gloss"], key, page, r.get("checked") in ("page", "card")))
    for pg in notes():
        out += [(e["form"], e["gloss"], *note_cite(pg), e.get("status") not in ("unsure", "one_reading")) for e in pg.get("entries", []) + pg.get("sentences", [])
                if e.get("form") and e.get("gloss") and re.match("Catawba|Saraw|Esaw|$", e.get("language") or "")]
    for e in read(SPECK1913)["words"] if SPECK1913.exists() else []:
        out.append((e["form"], e["english"], "speck1913", str(e["printed_pages"][0]), "[?]" not in e["form"]))
    for e in read(SWANTON1918)["words"] if SWANTON1918.exists() else []:
        out.append((e["form"], "; ".join(x for x in (e["english"], e.get("plant")) if x), "swanton1918", str(e["printed_page"]), True))
    return out + _compiled(out)


def _compiled(held):
    """Words in Taukchiray's dictionary that their own collector's work hasn't already given us. A copy of a word we hold from the same
    person is not a second witness: it is kept only where he adds a meaning. Where he gives no English for a word, its meaning is the entry it stands under."""
    own, out = {}, []
    for f, g, key, _, _ in held:
        own.setdefault(bare(f), []).append((key, set(terms(g))))
    for e in read(DICTIONARY) if DICTIONARY.exists() else []:
        if re.search("[A-Z]{2}", e["form"]) and e["who"] not in ("Speck", "Gilbert Blue"):
            continue                    # his English-style respellings of words from Siebert's letters: a sound guide, not a record
        form, who = e["form"].removeprefix("SUFFIX "), re.sub(r"^(also |all )?(from )?", "", e["collector"].strip("()\" "), flags=re.I)
        under = [re.sub(r"\(.*?\)|[,;]? ?\bpage [IVX]+|, [IVX]+$|#\d+|\u2022|\"", "", h).strip(" ,;").lower() for h in e["headings"]]
        gloss = "; ".join(dict.fromkeys([g for g in e["english"] if re.search(r"\w", g)] or [h for h in under if h]))
        mine = FIRSTHAND.get(e["who"].split(" & ")[0], ())
        if re.match(r"\d|on this page", who) and e["who"]:
            who = f"{e['who']}, {re.search(r'[0-9]{4}(-[0-9]+)?', who)[0]}"
        have = {t for key, g in own.get(bare(form), []) if mine and key.startswith(mine) for t in g}
        if have and mine == ("swanton",):         # he copied these from Swanton's article, adding only what an encyclopedia says of the plant
            continue
        if gloss and not (have and all(set(terms(x)) <= have for x in re.split(r"[;,]", gloss))):
            out.append((form, gloss, "taukchiray_dict", f"{e['pages'][0]}, from {who or 'a collector he does not name'}", e["status"] != "unsure"))
    return out


@functools.lru_cache(None)
def dialects():
    """Catawba words recorded in both Esaw and Saraw, and the Lawson words compared with them."""
    d = read(LANG / "dialect_pairs.json")
    return d["pairs"], [w for w in d["woccon"] if not hidden(w["lawson"], w["gloss"])]


@functools.lru_cache(None)
def history():
    """When and in which dialect each source was written down, possible loans, and whose change each sound change is."""
    return read(LANG / "catawba_history.json")


@functools.lru_cache(None)
def recorded(key, page="", form=""):
    """'1881, Saraw, words mixed': when a source was written down and its dialect. A word from Taukchiray's dictionary goes by its own collector.
    A word of Gatschet's that has been sorted goes by the word: '1881, an Esaw form'."""
    h, page, year = history(), str(page or ""), ""
    s = h["sources"].get(key)
    if key == "taukchiray_dict":
        who = page.partition(", from ")[2]
        year = (re.search(r"\b1[78]\d\d\b|\b19\d\d(?:-\d+)?", who) or [""])[0]
        s = next((x for x in h["sources"].values() if re.search(rf"\b{x['who'].split(',')[0]}\b", who) and (x["when"][-4:] == year or x["dialect"] != "unmarked")), None)
        s = s and {**s, "when": year or s["when"]}
    if not s:
        return year
    if s["who"] == "Gatschet":
        got = next((w for w in h["gatschet_words"]["words"] if form in w["forms"]), None)
        return f"{s['when']}, " + (f"{'an Esaw' if got['side'] == 'esaw' else 'a Saraw'} form{', weakly' if got['weak'] else ''}" if got else "Gatschet's words are mixed, this one not settled")
    return ", ".join([s["when"], h["dialects"][s["dialect"]]] + (["but its words are mixed"] if s.get("mixed") else []))


def origin(rules):
    """Whose change the approved rules describe: {'in both Catawba dialects, not in Woccon': [cites]}. Rules with no known origin give nothing."""
    h = history()
    return {h["origins"][c["origin"]]: c["cite"] for c in h["changes"] if c["origin"] != "uncertain" and set(c["rules"]) & set(rules)}


@functools.lru_cache(None)
def siouan():
    """{entry number: (meaning, {language: form})} for the proto-languages and the southeastern relatives."""
    out = {}
    for f in sorted(CSD.glob("csd-contribution-*.csv")) if CSD.exists() else []:
        with open(f, encoding="utf-8") as h:
            for r in csv.DictReader(h):
                if r["Language_ID"] in PROTO or r["Language_ID"] in ("bi", "of", "tu"):
                    out.setdefault(int(r["Parameter_ID"]), (r["Parameter_name"], {}))[1].setdefault(r["Language_ID"], r["Value"])
    return out


# ---- sounding alike
LIKE = [set("pbmw"), set("tdnrl"), set("kgq"), set("szšžčcx"), set("yiže"), set("hʔ"), set("uow"), set("ae"), set("rlny")]


@functools.lru_cache(None)
def _segs(form):
    s = u.normalize("NFD", re.sub(r"\(.*?\)", "", form.split(",")[0].split("~")[0].lower())).translate(str.maketrans({"ə": "a", "ʌ": "a", "ɔ": "o", "ŋ": "n"}))
    s = re.sub("([aeiou])\u0301?\u0328\u0301?", r"\1ⁿ", s)                  # a nasal hook, and Lawson's n or m after a vowel, are one thing
    s = re.sub(r"(?<=[aeiou])[nm](?![aeiounm\u0301ⁿ])", "ⁿ", s)
    s = re.sub(r"sh", "š", re.sub(r"ch", "č", re.sub(r"ee", "i", re.sub(r"oo", "u", re.sub(r"a[uw](?=[^aeiou]|$)", "a", s)))))
    out = []
    for c in s:
        if c.isalpha() or c == "ⁿ":
            c = u.normalize("NFC", c)
            if not (out and out[-1] == c):
                out.append(c)
    return tuple(out)


def unlike(a, b, inside=False):
    """0 the same, 1 nothing alike. A swap inside a group of similar sounds costs less, and vowels cost less than consonants.
    inside: b is a possible root of a, so sounds of a left over at either end cost only a fifth."""
    A, B = _segs(a), _segs(re.sub(r"^\W*h?i-", "", b) if inside else b)
    if not A or not B:
        return 1.0
    cost = lambda c: .3 if c == "ⁿ" else .5 if c in "aeiou" else 1.0
    if inside:
        return min(_far(A[i:j], B, cost) + .2 * sum(map(cost, A[:i] + A[j:])) for i in range(len(A)) for j in range(i + 1, len(A) + 1)) / max(sum(map(cost, B)), 2)
    return min(1.0, _far(A, B, cost) / max(sum(map(cost, A)), sum(map(cost, B))))


def _far(A, B, cost):
    row = [0.0]
    for y in B:
        row.append(row[-1] + cost(y))
    for x in A:
        new = [row[0] + cost(x)]
        for j, y in enumerate(B):
            swap = 0 if x == y else .35 * max(cost(x), cost(y)) if any(x in g and y in g for g in LIKE) or (x in "aeiou" and y in "aeiou") else max(cost(x), cost(y)) + .3
            new.append(min(row[j] + swap, row[j + 1] + cost(x), new[j] + cost(y)))
        row = new
    return row[-1]


@functools.lru_cache(None)
def _all_forms():
    """Every form of any meaning, once: (language, form, meaning, where)."""
    pool = [("Woccon", f, g, w) for f, g, w in woccon()]
    pool += [("Catawba", f, g, k) for f, g, k, _, _ in catawba() if len(_segs(f)) > 2 and " " not in f.strip()]
    for n, (g, forms) in siouan().items():
        for l, f in forms.items():
            if "[" not in f and "*" in f and len(_segs(re.sub(r"^\W*h?i-", "", f))) > 2:
                pool.append((PROTO.get(l, l), f, g, f"csd2015 entry {n}"))
    out = {}
    for r in pool:
        out.setdefault((r[0], bare(r[1]), r[2].lower()), r)
    return list(out.values())


def sounds_like(form, near=lambda gloss: False, limit=6):
    """Two short lists: the nearest forms of any meaning, and the nearest whose meaning is asked about or related.
    `luck` is how many forms of any meaning are at least as close, so a match that hundreds would pass is plain to see."""
    rows = sorted((round(unlike(form, r[1], inside=True), 3), *r) for r in _all_forms() if bare(r[1]) != bare(form))
    show = lambda got: [{"unlike": d, "language": l, "form": f, "gloss": g, "where": w, "luck": sum(x[0] <= d for x in rows), "of": len(rows)} for d, l, f, g, w in got[:limit]]
    return {"any meaning": show(rows), "this or a related meaning": show([r for r in rows if near(r[3])])}


# ---- the page
def leads(asked, seen):
    """Catawba forms under a shifted meaning that the page doesn't already have: [(why, row)]."""
    out, links = {}, [x for m in asked for x in shifted(m)]
    one = {t for m in asked for t in [terms(m)] if len(t) == 1 for t in t}
    for r in catawba():
        if (bare(r[0]), r[1]) in seen:
            continue
        why = next((y for w, y in links if _near(r[1], w) == 2), None)
        why = why or next((f"English ‘{t}’ is {' + '.join(_halves(t))}" for t in terms(r[1]) if one & set(_halves(t))), None)
        if why:
            out.setdefault((bare(r[0]), r[1].lower()), (why, r))
    return sorted(out.values(), key=lambda x: (x[0], x[1][1].lower(), x[1][0]))


def gather(meaning, also=(), form=None, sounds=True):
    asked = [m for m in (meaning, *also) if m]
    want = [terms(m) for m in asked]
    parts = [[t] for w in want for t in w if len(w) > 1]
    rel = [[_stem(r)] for r in dict.fromkeys(x for m in asked for x in related(m)) if [_stem(r)] not in want + parts]

    def level(gloss):
        if any(_near(gloss, w) == 2 for w in want): return "this meaning"
        if any(_near(gloss, w) for w in want + parts): return "contains it, or one of its words"
        if any(_near(gloss, w) == 2 for w in rel): return "a related meaning"
        return None
    pick = lambda rows, g: [(lv, r) for lv, r in ((level(g(r)), r) for r in rows) if lv]
    use = rule_base.use()
    always = {i for a in use["ask"] for i in a["rules"]} | {i for i in rule_base.rules() if i.startswith(("section_morphology", "section_syntax"))}
    rec = pick([*woccon(), *made()], lambda r: r[1])
    forms = {bare(r[0]) for lv, r in rec if lv != "a related meaning" and len(bare(r[0])) > 3}
    says = lambda t: any(set(w) <= set(terms(t)) for w in want + parts) or any(f in re.sub(r"[^a-z]", "", x) for x in t.lower().split() for f in forms)
    rules = rule_base.rules()
    cat = pick(catawba(), lambda r: r[1])
    sio = pick(sorted(siouan().items()), lambda r: r[1][0])
    pairs = pick(dialects()[0], lambda r: r["gloss"])
    old = [w for w in read(LANG / "older_forms.json")["words"] if level(w["gloss"])]
    loans = pick(history()["loans"], lambda r: r["gloss"])
    changes = [c for c in history()["changes"] if any(level(g) == "this meaning" for g in c.get("glosses", ())) or any(lv == "this meaning" and d["pattern"] == c.get("pattern") for lv, d in pairs)]
    heard = [form] if form else [r[0] for lv, r in rec if lv == "this meaning"][:3] or [r[0] for lv, r in rec if lv != "a related meaning"][:3]
    page = {"meaning": meaning, "also": list(also), "related": [r[0] for r in rel], "recorded": rec,
            "rules_always": [rules[i] for i in rules if i in always], "rules_mention": [r for i, r in rules.items() if i not in always and says(r.text)],
            "built": built(), "community": community(), "parts": pick(named_parts(), lambda r: r["means"]), "catawba": cat, "loans": loans, "changes": changes, "dialects": pairs, "leads": leads(asked, {(bare(r[0]), r[1]) for _, r in cat}), "remarks": remarks([w for w in want if w]), "siouan": sio, "older": old, "sounds": {f: sounds_like(f, level) for f in heard} if sounds else {}}
    here = lambda rows: any(lv == "this meaning" for lv, _ in rows)
    gaps = [f"No {n} for this meaning" for n, rows in (("Woccon word", rec), ("Catawba word", cat), ("Siouan entry", sio)) if not here(rows)]
    if not siouan():
        gaps.append("The Siouan dictionary isn't on this computer (data/csd_2015), so it was not searched")
    hid = [s for s in _sets() if s["id"] in locked()[0] and level(s["gloss"])]
    if hid:
        gaps.append(f"{len(hid)} recorded Woccon word{'s' if len(hid) > 1 else ''} near this meaning not shown: held back for the test")
    page["gaps"] = gaps + unread()
    return page


def unread():
    """What is known to exist and isn't searchable here yet."""
    out = [f"Siebert's card file: {sum(pg['page'].startswith('card_') for pg in notes())} of its 1,801 pictures are searchable so far", "Taukchiray's dictionary: 'Speck' covers his field notes of 1913-1944, so a form of his there may be from any of those years", "Voorhis 1984: only the forms Siebert corrected or marked are searchable; pp. 27-28 are not in hand"]
    if not notes():
        out.append("Siebert's handwritten notes (data/page_reread): not on this computer")
    return out


def must_answer(meaning, also=(), newly_built=False):
    """{id: what it is} that a suggested word must use or leave out with a reason."""
    p, out = gather(meaning, also, sounds=False), {}
    for lv, (f, g, who) in p["recorded"]:
        if lv == "this meaning":
            out[f"woccon:{bare(f)}"] = f"{f} ‘{g}’ ({who})"
    for lv, (f, g, key, page, _) in p["catawba"]:
        if lv == "this meaning":
            k = f"catawba:{key}"
            out[k] = (out[k] + "; " if k in out else f"{key}: ") + f"{f} ‘{g}’"
    for lv, d in p["dialects"]:
        if lv == "this meaning":
            out[f"dialects:{d['gloss']}"] = f"Esaw {d['esaw']}, Saraw {d['saraw']} ‘{d['gloss']}’: say which is followed and why"
    for lv, x in p["loans"]:
        if lv == "this meaning":
            out[f"loan:{x['id']}"] = f"{x['form']} ‘{x['gloss']}’ may be borrowed from {x['from']} ({x['sure']}): say what that changes"
    for c in p["changes"]:
        if c["origin"] == "levelled":
            out[f"change:{c['id']}"] = f"{c['what']}: say which is followed and why"
    for lv, (n, (g, _)) in p["siouan"]:
        if lv == "this meaning":
            out[f"csd:{n}"] = f"Siouan dictionary entry {n} ‘{g}’"
    if newly_built:
        out.update({f"built:{b['id']}": f"{b['lawson']} ‘{b['gloss']}’ = {pieces(b)}" for b in p["built"]})
    return out


pieces = lambda b: " + ".join(f"{x['form']} ‘{x['means']}’" for x in b["parts"])


def unanswered(word):
    """What the page for this word shows that the word neither uses nor gives a reason for leaving out: {id: what it is}.
    Used means: a part or a record has that form, or the word cites that Siouan entry. Anything else needs a line in `considered`."""
    ask = word["lookup"]
    forms = {bare(x["form"]) for k in ("parts", "records") for x in word[k]}
    said = {i for c in word.get("considered", []) for i in c["ids"]} | {f"csd:{n}" for n in re.findall(r"csd2015:entry (\d+)", json.dumps(word))}
    p = gather(ask["meaning"], ask.get("also", ()), sounds=False)
    said |= {f"woccon:{bare(r[0])}" for _, r in p["recorded"] if bare(r[0]) in forms} | {f"catawba:{r[2]}" for _, r in p["catawba"] if bare(r[0]) in forms}
    said |= {f"built:{b['id']}" for b in p["built"] if b["id"] in forms}
    told = json.dumps(word, ensure_ascii=False)
    said |= {f"dialects:{d['gloss']}" for _, d in p["dialects"] if "Esaw" in told and "Saraw" in told and d["esaw"] in told and d["saraw"] in told}
    said |= {f"loan:{x['id']}" for _, x in p["loans"] if x["form"] in told and re.search("borrow|loan", told)}
    return {k: v for k, v in must_answer(ask["meaning"], ask.get("also", ()), word["kind"] == "newly built").items() if k not in said}


def text(p):
    o, line = [], "-" * 60
    say = o.append
    say(f"EVIDENCE FOR: {p['meaning']}" + (f" (also: {', '.join(p['also'])})" if p["also"] else ""))
    def block(rows, fmt):
        for lv in ("this meaning", "contains it, or one of its words", "a related meaning"):
            got = [fmt(r) for l, r in rows if l == lv]
            if got:
                say(f" {lv}:"); o.extend("   " + g for g in dict.fromkeys(got))
        if not rows: say("   nothing")
    say(f"\n1. RECORDED IN WOCCON\n{line}"); block(p["recorded"], lambda r: f"{r[0]} ‘{r[1]}’, {r[2]}")
    say(f"\n2. WOCCON PATTERNS\n{line}\n Lawson's words built from pieces:")
    for b in p["built"]: say(f"   {b['lawson']} ‘{b['gloss']}’ = {pieces(b)} [{', '.join(b['cite'])}]")
    joined = [w for w in p["community"] if len(w["parts"]) > 1]
    count = lambda o: sum(w["order"] == o for w in joined)
    say(f" how the community builds new words today, by Rebecca Fecher [fecher2026:list]. A guide for new words, not evidence of 1709. Main word first in {count('main word first')}, describing word first in {count('describing word first')}:")
    o.extend(f"   {w['woccon']} ‘{w['english']}’ = {pieces(w)}" + (f" ({w['note']})" if w.get("note") else "") for w in joined)
    say(" word parts with this meaning (all of them: python -m woccon_reconstruction.part_inventory):")
    o.extend([f"   {r['piece']} ‘{r['means']}’, {r['kind']}: {', '.join(r['words']) or 'community list, ' + r['community']}" + ("; not for building words" if r["use"] == "no" else "") for _, r in p["parts"]] or ["   none"])
    say(" approved rules on order, endings and compounds:"); o.extend(f"   {r.id}: {r.text[:260]}" for r in p["rules_always"])
    say(" other approved rules that mention it:"); o.extend([f"   {r.id}: {r.text[:260]}" for r in p["rules_mention"]] or ["   none"])
    say(f"\n3. CATAWBA\n{line}"); block(p["catawba"], lambda r: f"{r[0]} ‘{r[1][:80]}’ [{r[2]}:{r[3] or 'page not noted'}]" + (f" {recorded(r[2], r[3], r[0])}" if recorded(r[2], r[3]) else "") + ("" if r[4] else " (not double-checked)"))
    if p["loans"]: say(" may be borrowed, so no evidence of older Catawban (" + history()["loans_note"] + "):")
    for _, x in p["loans"]: say(f"   {x['form']} ‘{x['gloss']}’, {x['sure']}: from {x['from']}. {x['says']}; compare {x['compare']} [{', '.join(x['cite'])}]. {x['woccon']}")
    if p["changes"]: say(" whose change it is:")
    for c in p["changes"]: say(f"   {c['what']}: {history()['origins'][c['origin']]}. {c['so']} [{', '.join(c['cite'])}]")
    if p["dialects"]: say(" recorded in both dialects (neither is the older one throughout: docs/RECONSTRUCTION_METHODOLOGY.md, Esaw and Saraw side by side):")
    for _, d in p["dialects"]: say(f"   ‘{d['gloss']}’: Esaw {d['esaw']}, Saraw {d['saraw']} [{', '.join(d['cite'])}]" + "".join(f"; {d[k]}" for k in ("labels", "note") if d.get(k)))
    like = [w for w in dialects()[1] if any(d["gloss"] in w.get("pairs", [w["gloss"]]) for _, d in p["dialects"])]
    for w in like: say(f"   Lawson's {w['lawson']} ‘{w['gloss']}’ is closer to {w['like'].title()}: {w['why']} [{', '.join(w['cite'])}]")
    if p["leads"]: say(" leads: the meaning may have shifted (places to look, never evidence on their own):")
    for why in dict.fromkeys(w for w, _ in p["leads"]):
        say(f"   {why}:"); o.extend(f"     {r[0]} ‘{r[1][:80]}’ [{r[2]}:{r[3] or 'page not noted'}]" + ("" if r[4] else " (not double-checked)") for w, r in p["leads"] if w == why)
    if p["remarks"]: say(" Siebert's own remarks:"); o.extend(f"   {t[:300]} [{pg}]" for pg, t in p["remarks"])
    say(f"\n4. SIOUAN RELATIVES\n{line}"); block(p["siouan"], lambda r: f"entry {r[0]} ‘{r[1][0]}’: " + "; ".join(f"{PROTO.get(l, l)} {f}" for l, f in r[1][1].items()))
    for w in p["older"]: say(f"   older forms, ‘{w['gloss']}’: " + "; ".join(f"{x['form']} ({x['by']})" for x in w.get("proto_siouan", [])) + f" {w.get('note', '')[:200]}")
    say(f"\n5. SOUNDS LIKE IT (leads only, never evidence on their own)\n{line}")
    for f, rows in p["sounds"].items():
        for k, got in rows.items():
            say(f" {f}, {k}:"); o.extend([f"   {r['form']} ‘{r['gloss'][:60]}’, {r['language']} [{r['where']}]; {r['luck']} of {r['of']} forms are this close" for r in got] or ["   nothing"])
    say(f"\n6. NOT FOUND, OR NOT SEARCHED\n{line}"); o.extend("   " + g for g in p["gaps"])
    return "\n".join(o)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("meaning"); ap.add_argument("--also", action="append", default=[]); ap.add_argument("--form")
    a = ap.parse_args()
    print(text(gather(a.meaning, a.also, a.form)))
