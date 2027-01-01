#!/usr/bin/env python3
"""Check woccon_language/catawba_grammar/grammar.json and make docs/CATAWBA_GRAMMAR.md from it.

  python scripts/check_catawba_grammar.py           check only
  python scripts/check_catawba_grammar.py --write   check, then write the readable grammar
  python scripts/check_catawba_grammar.py --check   check, and fail if the readable grammar is out of date

It fails on a missing citation, a quote or form that isn't in our reading of that page, a paradigm that points nowhere, an
empty cell with no gap listed, or anything held back for the blind test. Only Unicode spelling and spacing are evened out
before comparing. Readings that aren't on this machine are skipped, and it says so. A quote read by eye from a page picture,
with no typed reading to compare, must say "by_eye"; those are counted, never passed silently.

Catawba is comparison evidence. Nothing here is a Woccon rule.
"""
import argparse, functools, json, re, subprocess, sys, unicodedata as u
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from woccon_reconstruction import evidence as ev  # noqa: E402

GRAMMAR = ROOT / "woccon_language/catawba_grammar/grammar.json"
DOC = ROOT / "docs/CATAWBA_GRAMMAR.md"
DIALECTS = {"esaw": "Esaw", "saraw": "Saraw", "saraw_speaker": "from a mostly Saraw speaker", "unmarked": "dialect not marked"}
CELLS = OrderedDict([("1sg", "I / my"), ("2sg", "you (one) / your"), ("3sg", "he, she, it / his, her"), ("1pl", "we / our"), ("2pl", "you (several) / your"), ("3pl", "they / their")])
TOPICS = OrderedDict([
    ("sounds", "Sounds"), ("sound_changes", "Sound changes"), ("stress_length", "Stress and length"), ("possession", "Who owns it"),
    ("pronouns", "Pronouns"), ("agreement", "How verbs show who is acting"), ("instruments", "By hand, by foot, by mouth"),
    ("directions", "Direction prefixes"), ("mood_aspect", "Mood, tense and aspect"), ("negation", "Saying no"), ("questions", "Questions"),
    ("commands", "Commands"), ("plural_reduplication", "Plural and doubling"), ("compounding", "Making nouns and joining words"),
    ("noun_endings", "Diminutive and other noun endings"), ("articles", "The, this, that"), ("postpositions", "Postpositions"),
    ("word_order", "Word order"), ("linking", "Linking sentences"), ("numbers", "Numbers"), ("dialects", "Esaw against Saraw"),
    ("speakers", "Speakers and periods")])


def readings_roots():
    """This checkout first, then the main one: the page readings are too big for git, so a worktree doesn't have them."""
    out = [ROOT]
    try:
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        if common and Path(common).parent not in out:
            out.append(Path(common).parent)
    except OSError:
        pass
    return out


def find(rel):
    return next((r / rel for r in readings_roots() if (r / rel).exists()), None)


def even(s, join=True):
    """Unicode spelling and spacing only: one way of writing each letter and quote mark, no spaces, and words cut at a line end joined."""
    if join:
        s = re.sub(r"-\s*\n\s*", "", s)
    s = s.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x00AD: None})
    return re.sub(r"\s+", "", u.normalize("NFC", u.normalize("NFD", s)))


STRIPS = {  # source: folders under data/page_reread/double_read_20261223
    "siebert1945a": ["siebert1945_partI"], "siebert1945b": ["siebert1945_partII"], "gatschet1900": ["gatschet1900"], "lieber1858": ["lieber1858"],
    "matthews1967": ["matthews1967_p02_15", "matthews1967_p03-14", "matthews1967_p16-19"]}


def _join(texts):
    """Strips of one page overlap: drop the lines of the next strip that repeat the end of the last."""
    key, page = (lambda s: re.sub(r"\W", "", s.lower())), []
    for t in texts:
        lines = [x for x in t.splitlines() if x.strip() and x.strip() != "[cut]"]
        k = next((k for k in range(min(8, len(lines), len(page)), 0, -1) if [key(x) for x in page[-k:]] == [key(x) for x in lines[:k]]), 0)
        page += lines[k:]
    return "\n".join(page)


@functools.lru_cache(None)
def pages(source):
    """{printed page: [every reading of it]}, or None when that reading isn't on this machine."""
    out = {}
    add = lambda p, t: out.setdefault(str(p), []).extend({even(t), even(t, False)})      # a line may also end in a prefix, du-
    if source in STRIPS:
        base = [find("data/page_reread/double_read_20261223/" + d) for d in STRIPS[source]]
        if not all(base):
            return None
        for b in base:
            for reader in sorted(b.glob("reader_*")):
                strips = {}
                for f in reader.glob("out/p*.txt"):
                    p, *rest = [int(x) for x in re.findall(r"\d+", f.stem)]
                    strips.setdefault(p, []).append((rest, f.read_text(encoding="utf-8")))
                for p, ts in strips.items():
                    ts = [t for _, t in sorted(ts)]
                    for t in [*ts, _join(ts)]:
                        add(p + ev.SCAN_TO_PRINT[source], t)
    elif source in ("siebert_cards", "siebert_ling_notes", "siebert_notes"):
        if not ev.notes():
            return None
        for pg in ev.notes():
            s, p = ev.note_cite(pg)
            if s != source:
                continue
            for k in ("entries", "sentences", "verb_forms", "statements"):
                for x in pg.get(k) or []:
                    if isinstance(x, dict):
                        if x.get("struck"):
                            continue
                        for v in (x.get("text"), x.get("form"), x.get("gloss"), f"{x.get('form') or ''}={x.get('gloss') or x.get('person') or ''}"):
                            if v:
                                add(p, v)
                    else:
                        add(p, str(x))
            for v in (pg.get("what"), json.dumps(pg.get("sets") or [], ensure_ascii=False)):
                if v:
                    add(p, v)
    elif source == "speck1934":
        f = find("data/page_reread/speck1934_2026-12-30/settled.json")
        if not f:
            return None
        by = {}
        for l in json.loads(f.read_text(encoding="utf-8")):
            if l["state"] != "cut":                                    # a line sliced by the strip's edge loses marks
                by.setdefault(int(l["strip"][1:4]), []).append(l["text"])
        for p, ls in by.items():
            add(p, "\n".join(ls))
    elif source in ("speck1913", "voorhis1984"):
        f = find({"speck1913": "data/page_reread/speck1913_20261230/collected/speck1913.json", "voorhis1984": "data/page_reread/voorhis1984_20261230/collected/voorhis1984_pp25-29.json"}[source])
        if not f:
            return None
        for p in json.loads(f.read_text(encoding="utf-8"))["pages"]:
            add(p["printed_page"], "\n".join(p["text"]))
    elif source == "shea1984":
        f = find("data/page_reread/shea1984_20261230/pages.json")
        if not f:
            return None
        for p, ls in json.loads(f.read_text(encoding="utf-8")).items():
            add(int(p) + ev.SCAN_TO_PRINT["shea1984"], "\n".join(ls))
    elif source == "taukchiray":
        f = find("data/page_reread/taukchiray_20261230/collected/dictionary.json")
        if not f:
            return None
        for p in json.loads(f.read_text(encoding="utf-8")):
            for e in p["entries"]:
                add(p["page"], f"{e.get('form') or ''} = {e.get('english') or ''}")
                add(p["page"], e.get("form") or "")
            add(p["page"], p.get("heading") or "")
    elif source in ("rudes2004", "dutta_kaufman2020"):
        f = find("data/ingest_sources/" + {"rudes2004": "Rudes-PlaceNamesOfCofitachequi-2004.pdf", "dutta_kaufman2020": "Dutta-Kaufman-AnotherCatawbaLexicon-2020.pdf"}[source])
        try:
            import fitz
        except ImportError:
            return None
        if not f:
            return None
        for i, pg in enumerate(fitz.open(f), 1):
            add(i + {"rudes2004": 357, "dutta_kaufman2020": 0}[source], pg.get_text())
    elif source == "rudes2003":      # rough machine text of our own page pictures: good for his English, not for the forms
        d = find("data/review/archive_20261229")
        if not d:
            return None
        for f in d.glob("raw_0*.png.txt"):
            n = int(f.name[4:7])
            if n <= 37 and n != 19:
                add(n + 216 if n <= 18 else n + 215 if n <= 34 else n + 216, f.read_text(encoding="utf-8"))
    else:
        return None
    return out


def found(source, page, text):
    """True, False, or None when there is no reading here to compare with."""
    got = pages(source)
    if got is None:
        return None
    here = got.get(str(page))
    if here is None:
        return None if source in ("voorhis1984", "rudes2003") else False
    return any(even(text) in t for t in here)


def check(g):
    """[problems], and a tally of what was compared."""
    from gather_catawba_grammar import hides
    bad, n, skipped = [], Counter(), Counter()
    ids = [e["id"] for e in g["entries"]]
    bad += [f"{i}: this id is used twice" for i, c in Counter(ids).items() if c > 1]
    gap_ids = {x["id"] for x in g["gaps"]}

    def look(where, source, page, text, what, by_eye):
        r = found(source, page, text)
        if r is None:
            n[what + " with no typed reading here to compare"] += 1
            skipped[source] += 1
            if not by_eye and source not in ("rudes2003", "voorhis1984", "voorhis2003", "young_siebert2003") and pages(source) is not None:
                bad.append(f"{where}: no page {page} in our reading of {source}")
        elif r:
            n[what + " found in our reading"] += 1
        elif by_eye:
            n[what + " read by eye, not in the machine text"] += 1
        else:
            bad.append(f"{where}: {what} not on {source} p. {page}: {text}")

    def cite(where, source, page):
        if source not in g["sources"]:
            bad.append(f"{where}: unknown source {source}")
        elif not str(page or "").strip():
            bad.append(f"{where}: no page")
        else:
            return True

    for e in g["entries"]:
        w = e["id"]
        bad += [f"{w}: no {k}" for k in ("topic", "rule", "dialect", "scholars", "certainty", "why", "kind") if not e.get(k)]
        if e.get("topic") not in TOPICS:
            bad.append(f"{w}: unknown topic {e.get('topic')}")
        if e.get("dialect") not in DIALECTS:
            bad.append(f"{w}: unknown dialect {e.get('dialect')}")
        if not e.get("evidence"):
            bad.append(f"{w}: no evidence")
        if e.get("kind") == "our_reading" and len(e["examples"]) < 2:
            bad.append(f"{w}: our own reading needs two examples")
        for v in e.get("evidence") or []:
            if not v.get("quote"):
                bad.append(f"{w}: a citation without a quote")
            if not v.get("collected_by"):
                bad.append(f"{w}: no word on who collected it")
            if v.get("read") not in ("once", "twice", "searched"):
                bad.append(f"{w}: no word on how often the page was read")
            if cite(w, v["source"], v.get("page")) and v.get("quote"):
                look(w, v["source"], v["page"], v["quote"], "quotes", v.get("by_eye"))
        for x in e["examples"]:
            if cite(w, x.get("source"), x.get("page")):
                look(w, x["source"], x["page"], x["form"], "forms", x.get("by_eye"))
            if ev.hidden(x["form"], x.get("gloss") or ""):
                bad.append(f"{w}: an example is held back for the blind test")
        bad += [f"{w}: see {s}, which isn't there" for s in e.get("see") or [] if s not in ids]
    for p in g["paradigms"]:
        w = p["id"]
        if not p.get("entries"):
            bad.append(f"{w}: points at no entry")
        bad += [f"{w}: points at {i}, which isn't there" for i in p.get("entries") or [] if i not in ids]
        if p.get("topic") not in TOPICS or p.get("dialect") not in DIALECTS:
            bad.append(f"{w}: unknown topic or dialect")
        for c in p["cells"]:
            if c.get("form"):
                if cite(w, c.get("source"), c.get("page")):
                    look(w, c["source"], c["page"], c["form"], "forms", c.get("by_eye"))
                if ev.hidden(c["form"], c.get("gloss") or p["title"]):
                    bad.append(f"{w}: a cell is held back for the blind test")
                if c.get("second"):
                    look(w, c["source"], c["page"], c["second"], "forms", c.get("by_eye"))
                    if ev.hidden(c["second"], c.get("gloss") or p["title"]):
                        bad.append(f"{w}: a cell is held back for the blind test")
            elif c.get("gap") not in gap_ids:
                bad.append(f"{w}: {c['cell']} is empty and no gap is listed for it")
    for d in g["disagreements"]:
        if len(d.get("sides") or []) < 2:
            bad.append(f"{d['id']}: a disagreement needs two sides")
        for s in d.get("sides") or []:
            if cite(d["id"], s.get("source"), s.get("page")) and pages(s["source"]) and str(s["page"]) not in pages(s["source"]) and s["source"] not in ("voorhis1984", "rudes2003"):
                bad.append(f"{d['id']}: no page {s['page']} in our reading of {s['source']}")
        bad += [f"{d['id']}: points at {i}, which isn't there" for i in d.get("entries") or [] if i not in ids]
    for x in g["gaps"]:
        if not x.get("looked_in"):
            bad.append(f"{x['id']}: doesn't say where we looked")

    def strings(o, where):
        if isinstance(o, dict):
            for k, v in o.items():
                yield from strings(v, o.get("id") or where)
        elif isinstance(o, list):
            for v in o:
                yield from strings(v, where)
        elif isinstance(o, str):
            yield where, o
    bad += [f"{w}: something held back for the blind test" for w, s in strings({k: v for k, v in g.items() if k != "sources"}, "about") if hides(s)]
    return list(OrderedDict.fromkeys(bad)), n, skipped


def markdown(g):
    S, L = g["sources"], []
    add = L.append
    title = lambda s: S[s]["short"]
    cite = lambda x: f"{title(x['source'])}{', ' + S[x['source']].get('page_word', 'p.') + ' ' + str(x['page'])}"
    safe = lambda s: str(s).replace("|", "\\|")
    by = OrderedDict((t, [e for e in g["entries"] if e["topic"] == t]) for t in TOPICS)
    add("# Catawba grammar\n")
    add("Made by `scripts/check_catawba_grammar.py --write` from `woccon_language/catawba_grammar/grammar.json`. Change that file, not this one.\n")
    for x in g["about"]["lines"]:
        add(x + "\n")
    add("| Topic | Entries | Tables | Gaps |\n|---|---|---|---|")
    for t, name in TOPICS.items():
        add(f"| [{name}](#{re.sub(r'[^a-z0-9 -]', '', name.lower()).replace(' ', '-')}) | {len(by[t])} | {sum(p['topic'] == t for p in g['paradigms'])} | {sum(x['topic'] == t for x in g['gaps'])} |")
    add("\n## Signs and labels\n")
    for x in g["about"]["signs"]:
        add("- " + x)
    for t, name in TOPICS.items():
        add(f"\n## {name}\n")
        for e in by[t]:
            add(f"**{e['rule']}** `{e['id']}`\n")
            bits = [DIALECTS[e["dialect"]]] + ([e["person"]] if e.get("person") else []) + [f"certainty {e['certainty']}: {e['why']}", e["scholars"]]
            if e["kind"] == "our_reading":
                bits.insert(0, "our own reading of the examples, not a scholar's statement")
            add("- " + ". ".join(b[0].upper() + b[1:].rstrip(".") for b in bits) + ".")
            if e["examples"]:
                add("- Examples: " + "; ".join(f"*{safe(x['form'])}* ‘{x['gloss']}’" + (f" ({x['person']})" if x.get("person") else "") + f" [{cite(x)}{', ' + x['speaker'] if x.get('speaker') else ''}]" for x in e["examples"]))
            for v in e["evidence"]:
                how = {"once": "read once", "twice": "read twice", "searched": "found by search"}[v["read"]] + (", by eye" if v.get("by_eye") else "")
                add(f"- {cite(v)}: “{v['quote']}” Collected by {v['collected_by']}; {how}.")
            add("")
        for p in (p for p in g["paradigms"] if p["topic"] == t):
            add(f"### Table: {p['title']} `{p['id']}`\n")
            add(" ".join([DIALECTS[p["dialect"]][0].upper() + DIALECTS[p["dialect"]][1:] + "."] + ([p["note"]] if p.get("note") else []) + ["See " + ", ".join(f"`{i}`" for i in p["entries"]) + "."]) + "\n")
            two = any(c.get("second") for c in p["cells"])
            verb = any(c["cell"] in CELLS for c in p["cells"])
            add(f"| {'Person' if verb else 'Use'} | " + ("Plain form | Momentary form" if two else "Form") + " | Where |\n|" + "---|" * (4 if two else 3))
            for c in p["cells"]:
                mid = [f"*{safe(c['form'])}*" + (f" ‘{c['gloss']}’" if c.get("gloss") else ""), f"*{safe(c['second'])}*" if c.get("second") else ""] if c.get("form") else ["nothing recorded", ""]
                add(f"| {CELLS.get(c['cell'], c['cell'])} | " + " | ".join(mid if two else mid[:1]) + " | " + (cite(c) + ("; " + c["note"] if c.get("note") else "") if c.get("form") else f"gap `{c['gap']}`") + " |")
            add("")
        gaps = [x for x in g["gaps"] if x["topic"] == t]
        if gaps:
            add("### Not recorded, or not found\n")
            for x in gaps:
                add(f"- {x['missing']} Looked in: {x['looked_in']}. `{x['id']}`")
    add("\n## Where scholars disagree\n")
    for d in g["disagreements"]:
        add(f"**{d['question']}** `{d['id']}`\n")
        for s in d["sides"]:
            add(f"- {cite(s)}: {s['view']}")
        if d.get("our_note"):
            add(f"- Our note: {d['our_note']}")
        add("")
    add("## Sources\n")
    add("| Source | Speakers and collector | How we read it |\n|---|---|---|")
    for s in S.values():
        add(f"| {safe(s['title'])} | {safe(s['collected'])} | {safe(s['reading'])} |")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(L)) + "\n"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--write", action="store_true")
    a.add_argument("--check", action="store_true")
    a = a.parse_args()
    g = json.loads(GRAMMAR.read_text(encoding="utf-8"))
    bad, n, skipped = check(g)
    for b in bad:
        print("  -", b)
    print(f"{len(g['entries'])} entries, {len(g['paradigms'])} tables, {len(g['gaps'])} gaps, {len(g['disagreements'])} disagreements.")
    for k, v in sorted(n.items()):
        print(f"  {v} {k}")
    gone = [s for s in skipped if pages(s) is None and s in STRIPS or s in ("speck1934", "shea1984", "taukchiray", "rudes2004") and pages(s) is None]
    if gone:
        print("SKIPPED, the readings are not on this machine:", ", ".join(gone))
    if bad:
        sys.exit(f"{len(bad)} problems.")
    text = markdown(g)
    if a.write:
        DOC.write_text(text, encoding="utf-8")
        print("wrote", DOC.relative_to(ROOT))
    elif a.check and (not DOC.exists() or DOC.read_text(encoding="utf-8") != text):
        sys.exit("docs/CATAWBA_GRAMMAR.md is out of date: run with --write.")
    print("OK")


if __name__ == "__main__":
    main()
