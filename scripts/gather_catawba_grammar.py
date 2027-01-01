#!/usr/bin/env python3
"""Gather the Catawba grammar we already hold into one list: woccon_language/catawba_grammar/gathered.json.

    python scripts/gather_catawba_grammar.py           # write it
    python scripts/gather_catawba_grammar.py --check   # stop if it is out of date

Nothing is read again here: it collects word pieces, statements, verb tables and splits from records already made, puts copies together, marks
Esaw or Saraw where the source or speaker says so, and says how far each was checked. Catawba evidence for comparison only, never a Woccon rule.
"""
import collections
import functools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from panel_api.services.catawba_dialect import fold  # noqa: E402
from woccon_reconstruction import evidence as ev, piece_matches as pm, word_parts as wp  # noqa: E402

OUT = ev.LANG / "catawba_grammar" / "gathered.json"
CHECKED = ev.LANG / "catawba_grammar" / "checked.json"     # each statement taken from a book, against our readings of the page: right, corrected or left out
GRAMMAR = re.compile(r"prefix|suffix|ending|enclitic|plural|singular|person\b|possess|imperative|command|interrog|question|modal|mood|tense|aspect|future|negat|instrumental|locative|reflexive|"
                     r"causative|transitiv|indefinite|demonstr|article|particle|nominal|diminut|by hand|by foot|by mouth|action by|proximal|perfective|punctual|stative", re.I)
TOPICS = [     # a statement goes to the first that fits
    ("dialects", r"\bSaraw|\bEsaw|dialect"),
    ("sounds", r"vowel|consonant|nasal|stress|accent|length|phonem|alloph|contract|elision|elid|assimil|syncop|drops? out|voiced|voiceless|glottal|diphthong|sound"),
    ("pieces", r"prefix|suffix|infix|enclitic|particle|morphem|instrumental|locative|pronom|possess|plural|ending|stem\b|\broot\b|reduplic"),
    ("building", r"compound|word order|\bSOV\b|modifier|verb|noun|adjective|inflect|tense|aspect|mood|imperative|interrog|negat|conjugat|sentence|clause"),
]
OFF = re.compile(r"English|Hart\b|Harms|Uralic|Altai|Indo-European|Algonqui|stomach|medicin", re.I)     # Siebert used some cards for other languages and for uses of plants
READ = {"gatschet1900", "lieber1858", "matthews1967", "siebert1945a", "siebert1945b", "speck1934"}     # every page read twice from the scan, in data/page_reread (double_read_20261223, speck1934_2026-12-30)
DIGITAL = {"dutta_kaufman2020"}     # its PDF holds real text, marks included
LABELS = set("person singular plural first second third action suffix prefix ending verb noun mood mode stem word many place".split())     # grammar words, not a meaning two pieces could share
CATAWBAN = re.compile(r"Catawba|Woccon|Saraw|Esaw", re.I)
COLLECTOR = {"siebert": "Siebert", "speck": "Speck", "voorhis": "Voorhis", "gatschet": "Gatschet", "lieber": "Lieber", "matthews": "Matthews", "rudes": "Rudes", "shea": "Shea", "dutta": "Dutta and Kaufman", "carter": "Carter"}
words = lambda t: re.findall(r"[a-z]{3,}", t.lower())
grams = lambda t: {tuple(w[i:i + 4]) for w in [words(t)] for i in range(len(w) - 3)}
collector = lambda c: next((v for k, v in COLLECTOR.items() if c.startswith(k)), c.split(":")[0])


@functools.lru_cache(None)
def pages():
    """The text layer of every book, page by page. Marks are lost in it, but it is good enough to find which page a passage is on."""
    import fitz
    out = {}
    for f in sorted((ROOT / "data/ingest_sources").glob("*.pdf")):
        if f.stat().st_size < 40e6:
            with fitz.open(f) as d:
                out[f.name] = [grams(p.get_text()) for p in d]
    return out


def book(notes):
    """The PDF most of a source's passages are in."""
    want = [grams(n.get("source_excerpt") or "") for n in notes]
    count = {name: sum(any(len(w & p) >= max(1, len(w) / 3) for p in pp) for w in want if w) for name, pp in pages().items()}
    best = max(count, key=count.get)
    return best if count[best] > len(notes) / 4 else None


def paper_notes():
    out = []
    for f in sorted((ev.LANG / "catawba_staging").glob("*.json")):
        d, src = ev.read(f), next((v for k, v in ev.STAGED.items() if k in f.name), f.stem)
        notes = [n for k in ("grammar_notes", "pronunciation_notes") for n in d.get(k) or []]
        pdf = book(notes) if notes else None
        for n in notes:
            want, page = grams(n.get("source_excerpt") or ""), None
            if pdf and want:
                score, at = max((len(want & p) / len(want), -i) for i, p in enumerate(pages()[pdf], 1))
                page = -at + ev.SCAN_TO_PRINT.get(src, 0) if score >= .4 else None
            out.append({"text": n["text"], "cite": f"{src}:{page or n.get('source_page') or '?'}", "about": "the language", "page": "found in the book" if page else "as first noted" if n.get("source_page") else "not known",
                        "excerpt": n.get("source_excerpt") or "", "read": "taken by a model, not checked"})
    return out


@functools.lru_cache(None)
def checked():
    return {(c["cite"], c["text"]): c for c in ev.read(CHECKED)["statements"]}


def statements():
    out, left, seen, card = [], collections.Counter(), {}, []
    for p in ev.notes():
        said = [s["text"].strip(" .") for s in p.get("statements") or [] if not s.get("struck")]
        if not p.get("entries") and any(OFF.search(s) for s in said) and not any(CATAWBAN.search(s) for s in said):
            left["not about grammar or sounds"] += len(said)     # a card on English or another language
            continue
        card += [{"text": s, "cite": ":".join(ev.note_cite(p)), "about": "one word" if p.get("entries") and ev.note_cite(p)[0] == "siebert_cards" else "the language", "page": "on the card or sheet", "excerpt": "", "read": "read twice"} for s in said]
    for s in card + paper_notes():
        if re.fullmatch(r"\W*(boxed\W*)?(weak|strong) verb\W*(boxed)?\W*", s["text"], re.I):
            left["verb class, kept with the verb"] += 1
            continue
        topic = next((t for t, r in TOPICS if re.search(r, s["text"], re.I)), None)
        c = checked().get((s["cite"], s["text"]))
        if c and c["verdict"] == "left out":
            left["a model's guess, or not about Catawba grammar, found on checking"] += 1
            continue
        if c:     # the model's own copy of the passage goes when its statement had to be corrected
            s = {**s, "read": "checked against the page", "cite": c.get("page", s["cite"]), **({"text": c["now"], "excerpt": ""} if "now" in c else {})}
        if not topic or len(re.findall(r"[^\W\d_]{2,}", s["text"])) < 3 or OFF.search(s["text"]) and not CATAWBAN.search(s["text"]):
            left["not about grammar or sounds"] += 1
        elif ev.hidden("", s["text"]) or hides(s["text"]):
            left["touches a word held back for the test"] += 1
        elif " ".join(words(s["text"])) in seen:
            seen[" ".join(words(s["text"]))]["also"].append(s["cite"])
        else:
            seen[" ".join(words(s["text"]))] = s = {"topic": topic, **s, "also": []}
            out.append(s)
    return out, left


@functools.lru_cache(None)
def _held():
    import build_word_review as b
    return b.held_back(), b.names_held_back


def hides(text):
    held, names = _held()
    return names(text, held)


def verb_class():
    out = {}
    for p in ev.notes():
        got = {m.lower() for s in p.get("statements") or [] if not s.get("struck") for m in re.findall(r"\b(weak|strong) verb", s["text"], re.I)}
        if len(got) == 1:
            out[":".join(ev.note_cite(p))] = got.pop()
    return out


def pieces():
    """Prefixes, endings and roots. Records with the same letters, the same side open and a shared meaning are one piece."""
    rows, held = [], 0
    for r in pm.records():
        f = re.sub(r"^[*|]|\|$", "", r["form"])
        if re.search(r"\s|/", f) or not re.match(r"[-–=].|.*[-–=]$", f):
            continue
        if ev.hidden("", r["gloss"]) or hides(r["gloss"]):
            held += 1
            continue
        a, z = bool(re.match("[-–=]", f)), bool(re.search("[-–=]$", f))
        label = bool(GRAMMAR.search(r["gloss"]))
        kind = "stem" if not label and (r["gloss"].lower().startswith("to ") or a and z) else "inside a word" if a and z else "ending" if a else "opening" if label else "stem"
        rows.append({**r, "kind": kind, "key": (fold(f).strip("-–="), kind)})
    groups = []
    for r in rows:
        t = set(ev.terms(r["gloss"]))
        g = next((g for g in groups if g["key"] == r["key"] and (g["terms"] & t or not t)), None)
        if not g:
            groups.append(g := {"key": r["key"], "terms": set(), "records": []})
        g["terms"] |= t
        g["records"].append(r)
    klass, out = verb_class(), []
    for g in groups:
        rec = g["records"]
        out.append({"form": rec[0]["form"], "kind": g["key"][1], "means": list(dict.fromkeys(r["gloss"] for r in rec)), "dialects": sorted({r["dialect"] for r in rec if r["dialect"]}),
                    "verb_class": sorted({klass[r["cite"]] for r in rec if g["key"][1] == "stem" and r["cite"] in klass}), "collectors": sorted({collector(r["cite"]) for r in rec}),
                    "read": "read twice" if any(r["checked"] for r in rec) else "read once", "records": [{k: r[k] for k in ("form", "gloss", "cite", "dialect")} for r in rec], "key": g["key"][0], "terms": g["terms"]})
    return out, held


def august():
    """The 44 items of August 2026, made before Siebert's cards were read: which of them the gathered pieces bear out."""
    return ev.read(ev.LANG / "catawba_grammar" / "morphemes.json")["items"]


def touching(parts, notes):
    """Say which Woccon pieces, unexplained words and leads each item bears on. Only a reason to look, never a match."""
    letters = lambda f: fold(f).strip("-–= ")
    for p in parts:
        p["touches"] = []
    by = collections.defaultdict(list)
    for p in parts:
        by[p["key"]].append(p)
    for (piece, means), m in pm.load().items():
        name, want = f"piece {piece} ‘{means}’", set(ev.terms(means))
        for p in parts:
            same_record = any((r["cite"], pm.nfc(r["form"])) == (f["cite"], pm.nfc(f["form"])) for f in m["forms"] for r in p["records"])
            if same_record or len(p["key"]) > 1 and p["key"] == letters(piece) and (want & p["terms"]) - LABELS:
                p["touches"].append(name)
    for l in wp.leads():
        said = {letters(w) for w in re.findall(r"[^\s,;()‘’\"]+", l["claim"]) if re.match(r"-|.*-$", w) or not w.isascii()}     # Catawba forms, not English words
        for k in said & set(by):
            if len(k) > 1:
                for p in by[k]:
                    p["touches"].append("lead on " + ", ".join(l["lawson"]))
    for w, g in wp.unexplained():
        bare = ev.bare(w)
        for p in parts:
            k = "".join(c for c in p["key"] if c.isalpha())
            if len(k) > 2 and (p["kind"] == "ending" and bare.endswith(k) or p["kind"] == "opening" and bare.startswith(k)):
                p["touches"].append(f"letters like the {'end' if p['kind'] == 'ending' else 'start'} of {w} ‘{g}’")
    names = [(w, re.compile(rf"(?<!\w){re.escape(w)}(?!\w)", re.I)) for w in {x for m in [w for w, _ in wp.unexplained()] for x in [m]}]
    for n in notes:
        n["touches"] = ["names Woccon"] if re.search("Woccon", n["text"]) else []
        n["touches"] += [f"names {w}" for w, r in names if len(w) > 4 and r.search(n["text"])]
        shown = {letters(x) for x in re.findall(r"(?<![\w-])-[^\s,;()‘’“”\"'.]+|(?<![\w-])[^\s,;()‘’“”\"'.-]+-(?![\w])", n["text"])}
        n["touches"] += sorted({f"has {p['form']}, on {t}" for k in shown for p in by.get(k, []) for t in p["touches"] if t.startswith(("piece", "lead"))})
        n["shows"] = sorted(k for k in shown if k)
        # a marked or hyphenated form can't be checked in a scan's text layer, which drops the marks: use our own reading, or the page
        n["check"] = "none" if n["read"] in ("read twice", "checked against the page") else "our reading of the page" if n["cite"].split(":")[0] in READ else "the book's own text" if n["cite"].split(":")[0] in DIGITAL else "page picture" if shown or not re.sub("[‘’“”–—…]", "", n["text"]).isascii() else "text of the passage"


def build():
    parts, held = pieces()
    notes, left = statements()
    touching(parts, notes)
    left["word pieces that touch a word held back"] = held
    said = collections.Counter(k for n in notes for k in n["shows"])
    side = lambda f: "ending" if f.startswith("-") else "opening" if f.endswith("-") else None
    bears = [{"form": m["form"], "means": m.get("gloss") or m.get("function") or "", "guess": m.get("confidence") == "heuristic",
              "borne_out": sorted({p["form"] for p in parts if p["key"] == fold(m["form"]).strip("-–=") and side(m["form"]) in (None, side(p["form"])) and (set(ev.terms(m.get("gloss") or m.get("function") or "")) & p["terms"]) - LABELS})} for m in august()]
    for p in parts:
        p["statements"] = said[p["key"]]
        del p["terms"], p["key"]
    for n in notes:
        del n["shows"]
    verbs = [{"cite": ":".join(ev.note_cite(p)), "verb": next((f"{e['form']} ‘{e['gloss']}’" for e in p.get("entries") or []), ""), "forms": [{"form": v["form"], "person": v.get("person", "")} for v in p["verb_forms"]]}
             for p in ev.notes() if p.get("verb_forms") and not any(ev.hidden("", e["gloss"]) or hides(e["gloss"]) for e in p.get("entries") or [])]
    splits = [{"cite": ":".join(ev.note_cite(p)), "form": e["form"], "gloss": e["gloss"], "split": e["parts"], "language": e["language"]} for p in ev.notes() for e in p.get("entries") or []
              if e.get("parts") and re.match("Catawba|Saraw|Esaw", e["language"]) and not (ev.hidden("", e["gloss"]) or hides(f"{e['gloss']} {e['parts']}"))]
    return {"about": "Made by scripts/gather_catawba_grammar.py from records we already hold. Catawba evidence for comparison, never a Woccon rule. Dialect is given only where the source or speaker says so. "
                     "'touches' is a reason to look, not a match.", "left_out": dict(left), "pieces": parts, "statements": notes, "verb_tables": verbs, "splits": splits,
            "dialect_pairs": len(ev.dialects()[0]), "august_2026": bears}


if __name__ == "__main__":
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("gathered.json is up to date" if ok else "gathered.json is out of date: run scripts/gather_catawba_grammar.py")
        raise SystemExit(not ok)
    OUT.write_text(text, encoding="utf-8")
    d = json.loads(text)
    print({k: len(d[k]) for k in ("pieces", "statements", "verb_tables", "splits")}, d["left_out"])
