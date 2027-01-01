"""The evidence behind a suggested Woccon word, and the gate that refuses one without it.

    problems = check(word)          # [] or a list of plain sentences; nothing is shown unless it is empty
    case = build(word)              # the working spelling, each sound with its reason and source, and its ratings

A suggested word lives in woccon_language/suggested_words.json. Rule from review, Dec 29, 2026: every new or
suggested word must show why it is the best guess from the evidence held, with sources, so reviewers can follow
the decision. It shows the best-supported guess. It can't show what speakers said.

Two routes, in this order (docs/RECONSTRUCTION_METHODOLOGY.md, "How a missing word is worked out"):
  regenerated  worked back from Catawba and forward through the approved rules
  newly built  only recorded Woccon words, joined in a way that is cited; used when the first route gives nothing, or gives Catawba back
Every sheet shows both: a regenerated word says what building from Woccon pieces would give (`built_instead`), a newly built one says what
working back gave (`tried`). A newly built word also says what stands first (`order`), because the community puts the main word first.
"""
from __future__ import annotations

import collections
import functools
import json
import re
import sys
import unicodedata as u
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "scripts")) if p not in sys.path]
from learn_sound_changes import align, load  # noqa: E402
from woccon_reconstruction import rule_base  # noqa: E402
from woccon_reconstruction.open_forms import Slot, _v, regenerate, split  # noqa: E402

LANG = ROOT / "woccon_language"
WORDS = LANG / "suggested_words.json"
SORTS = {"family", "made thing", "from a verb", "repeated", "number", "sentence", "plain"}
SPLIT = ROOT / "data/lawson_holdout_split.json"
CITE = re.compile(r"([a-z0-9_]+):(\d+(?:-\d+)?(?: n\. \d+)?|[ivxl]+|entry \d+|n\d+_p\d+|\d\d_\d{3}|list)")
MISSING = {("oliverio_rankin2003", "170"), ("oliverio_rankin2003", "175"), ("voorhis2003", "261")}   # pages not in hand
LEVELS = ["Very low", "Low", "Medium"]
# Rudes 2000 Appendix 1, item numbers: the Catawba word has the same meaning as the Woccon one. Sorted from his glosses by hand.
SAME = {4, 8, 9, 11, 12, 13, 18, 19, 20, 21, 25, 26, 31, 33, 39, 46, 52, 53, 54, 55, 57}
SAME_PLUS = {3, 14, 22, 27, 28, 45, 48}          # the same, with a piece added or swapped
COMPARED, MATCHED = 124, 65                      # items with a Catawba word to compare; matched for certain or in part
CHECKED = {"page": "checked on the page", "card": "checked on the card online", "rudes": "as printed by Rudes, checked on the page",
           "second-hand": "second-hand: not checked against the original page"}
plain = lambda s: u.normalize("NFC", "".join(c for c in u.normalize("NFD", s) if c != "\u0301"))   # accents aside
flat = lambda s: re.sub(r"[^a-z]", "", u.normalize("NFD", s.lower()))


@functools.lru_cache(None)
def data():
    read = lambda p: json.loads(p.read_text(encoding="utf-8"))
    sets = {s["id"]: s for s in read(LANG / "cognate_sets/rudes_carter_seed.json")["sets"]}
    locked = read(SPLIT)["test_ids"]
    lex = read(LANG / "dictionary_unified.json")["lexicon"]
    return {"sources": read(LANG / "older_forms.json")["sources"], "sets": sets, "locked": locked, "lexicon": lex}


@functools.lru_cache(None)
def pairs():
    """{Catawba sound: {Woccon sound: [(meaning, Lawson's spelling), ...]}} from the recorded words, locked ones left out."""
    seen = collections.defaultdict(lambda: collections.defaultdict(list))
    name = lambda x: u.normalize("NFC", x[0] + ("\u0328" if x[1] else ""))
    for p in load()[0]:
        s = data()["sets"][p["id"]]
        C = [x.heard for x in regenerate(s["catawba_form"]) if x.options != [" "]]
        W = [x for x in split(s["woccon_reconstituted"]) if x[0] != " "]
        al = align(tuple(u.normalize("NFD", name(c)) for c in C), tuple(u.normalize("NFD", name(w)) for w in W))
        both = [k for k, a in enumerate(al) if a[0] and a[1]]      # outside these is grammar, not sound change
        ci = wi = 0
        for k, a in enumerate(al):
            if a[0] and a[1] and both[0] <= k <= both[-1]:
                w = W[wi]
                item = (s["gloss"], s["lawson_form"])
                if item not in seen[kind(C[ci])][name(w) + ("·" if w[2] else "")]:
                    seen[kind(C[ci])][name(w) + ("·" if w[2] else "")].append(item)
            ci, wi = ci + bool(a[0]), wi + bool(a[1])
    return seen


def kind(heard):
    """Vowels are told apart by nasality and length; d, n, y by whether they begin the word."""
    b, nasal, long, start = heard
    return (b, nasal, long) if b in "aeiou" else (b, start if b in "dny" else None)


WOCCON = {"rudes2000", "carter1980", "rudes1985", "community_ew", "fecher2026"}      # where Woccon itself is written down, or built from
FIRST = {"main word", "describing word", "owner", "opening", "repeated"}          # what stands first in a built word; the community puts the main word there


def cites_ok(cites):
    """Problems with a list of 'source:page' strings."""
    if not cites:
        return ["no source"]
    out = []
    for c in cites:
        m = CITE.fullmatch(c)
        if not m:
            out.append(f"{c!r} is not source:page")
        elif m[1] not in data()["sources"]:
            out.append(f"{m[1]!r} is not a known source")
        elif (m[1], m[2]) in MISSING:
            out.append(f"{c}: that page is not in hand")
    return out


def slots(part):
    """One Slot per sound of a part; `reads` replaces what the rules say at a position, with its own reason and source."""
    if part["from"] == "list":          # a whole word as the word list spells it; no sound is worked out
        return [Slot([part["form"]], part["why"], cite=tuple(part["cite"]))]
    if part["from"] == "woccon":
        s = data()["sets"][part["id"]]
        why = f"recorded in Lawson's “{s['lawson_form']}”, which Rudes reads as *{s['woccon_reconstituted']}"
        out = [Slot([u.normalize("NFC", x.options[0])], why, cite=tuple(part["cite"])) for x in _as_written(part["form"])]
    else:
        out = regenerate(part["form"], esaw=part.get("esaw"), siouan_initial=part.get("siouan_initial"))
    for i, r in part.get("reads", {}).items():
        s = out[int(i)]
        out[int(i)] = Slot(r["options"], r["why"], "", tuple(r.get("cite", ())), (), s.heard if r.get("pairs") else (), s.rules)
    return out


def _as_written(form):
    return [Slot([_v(b, n, l, a) if b in "aeiou" else b]) for b, n, l, a in split(form)]


def tally(slot):
    """What the recorded pairs show for this sound: ([(sound, words)], note) or None if it wasn't worked out by rule."""
    if not slot.heard or slot.heard[0] == " ":
        return None
    got = sorted(pairs().get(kind(slot.heard), {}).items(), key=lambda x: -len(x[1]))
    count = {k: len(v) for k, v in got}
    first = count.get(plain(slot.options[0]), 0)
    lean = [k for k in (plain(o) for o in slot.options[1:]) if count.get(k, 0) > first]
    note = ("" if got else "No recorded pair shows this sound") + (f"The counts lean to {lean[0]}, not to the first choice" if lean else "")
    return got, note


@functools.lru_cache(None)
def spelling_record():
    """(first choice exactly right, right one among the options, words tried) for the stems of the recorded pairs.

    Not a clean test: the rules were drawn from these same words, so a new word should do no better.
    """
    name = lambda x: plain(_v(*x) if x[0] in "aeiou" else x[0])
    tup = lambda xs: tuple(_v(x[0], nasal=x[1]) if x[0] in "aeiou" else x[0] for x in xs)
    first = inside = n = 0
    for p in load()[0]:
        s = data()["sets"][p["id"]]
        C, W = ([x for x in split(s[k]) if x[0] != " "] for k in ("catawba_form", "woccon_reconstituted"))
        ss = [x for x in regenerate(s["catawba_form"]) if x.options != [" "]]
        al = align(tup(C), tup(W))
        both = [k for k, a in enumerate(al) if a[0] and a[1]]
        ci = wi = 0
        hits = []
        for k, a in enumerate(al):
            if both[0] <= k <= both[-1]:
                opts = [plain(o) for o in ss[ci].options] if a[0] and a[1] else []
                hits.append(opts.index(name(W[wi])) if a[1] and name(W[wi]) in opts else None)
            ci, wi = ci + bool(a[0]), wi + bool(a[1])
        n += 1
        first += all(h == 0 for h in hits)
        inside += None not in hits
    return first, inside, n


def asks(word):
    """The database rules that bear on this word but can't be applied by sound alone (rule_use.json, `ask`)."""
    forms = [u.normalize("NFD", p["form"]).replace("\u0301", "") for p in word["parts"] if p["from"] == "catawba"]
    out = []
    for a in rule_base.use()["ask"]:
        if not any(r in rule_base.rules() for r in a["rules"]):
            continue
        how, _, what = a["when"].partition(": ")
        if {"sort": lambda: what in word["sort"],
            "parts": lambda: len(word["parts"]) >= int(what),
            "from": lambda: any(p["from"] == what or what == "woccon" and p.get("lawson") for p in word["parts"]),
            "catawba": lambda: any(re.search(u.normalize("NFD", what), f) for f in forms)}[how]():
            out.append(a)
    return out


def rules_used(word):
    """Every approved rule behind this word, in the order it comes up: [Rule]."""
    ids = [r for p in word["parts"] for s in slots(p) for r in s.rules] + [r for a in asks(word) for r in a["rules"]]
    return [rule_base.rules()[r] for r in dict.fromkeys(ids) if r in rule_base.rules()]


def same_as_catawba(word):
    """True when the suggestion is simply the Catawba word: no recorded Woccon piece, and no sound comes out different."""
    if any(p["from"] != "catawba" for p in word["parts"]):
        return False
    return all(plain("".join(s.options[0] for s in slots(p))) == plain("".join(s.options[0] for s in _as_written(p["form"]))) for p in word["parts"])


def rating(word):
    """Two ratings and the lower of them. A rule of thumb, not a probability; the measured rates are shown beside it.

    used:   did Woccon have this word? Medium if Lawson recorded a piece of it, Low if not, Very low if besides that
            only one person wrote down the Catawba word.
    sounds: is it spelled right, if so? Medium if at most one sound is open, else Low.
    Neither goes above Medium: nothing here is recorded whole, and the first spelling is right less than half the time.
    `lower` can only lower the overall rating.
    A newly built word is rated on its pieces instead: Medium if Lawson recorded every one, Low if any is known only from a word list.
    """
    who = {r["who"] for r in word["records"] if r.get("whole", True)}
    piece = any(p["from"] == "woccon" for p in word["parts"])
    nopen = sum(len(s.options) > 1 for p in word["parts"] for s in slots(p))
    people = "Only one person" if len(who) == 1 else f"{len(who)} people"
    used = ("Medium" if piece else "Low" if len(who) > 1 else "Very low",
            f"{people} wrote down the Catawba word. "
            + ("Lawson recorded a piece of it in Woccon" if piece else "No piece of it is recorded in Woccon"))
    sounds = ("Medium" if nopen <= 1 else "Low",
              "No sound is left open" if not nopen else f"{nopen} sound{'s are' if nopen > 1 else ' is'} not settled")
    if word["kind"] == "newly built":
        lawson = all(p["from"] == "woccon" or p.get("lawson") for p in word["parts"])
        used = ("Medium" if lawson else "Low", "Nobody recorded the whole phrase. "
                + ("Lawson recorded every piece" if lawson else "At least one piece is known only from the community list"))
        sounds = ("Medium", "The pieces are spelled as the word lists have them, with no sound worked out")
    overall = min(used[0], sounds[0], key=LEVELS.index)
    why = "The lower of the two ratings below"
    low = word.get("lower")
    if low and LEVELS.index(low["to"]) < LEVELS.index(overall):
        overall, why = low["to"], low["why"]
    return {"overall": (overall, why), "used": used, "sounds": sounds}


def check(word):
    """Everything that stops this word from being shown."""
    d, bad = data(), list(rule_base.problems())
    need = lambda where, cites: bad.extend(f"{where}: {p}" for p in cites_ok(cites))
    for k in ("id", "gloss", "kind", "sort", "summary", "parts", "records", "siouan", "for", "against", "would_change"):
        if not word.get(k):
            bad.append(f"{k} is missing")
    if bad:
        return bad
    if word["kind"] not in ("regenerated", "newly built"):
        bad.append(f"kind {word['kind']!r} should be 'regenerated' or 'newly built'")
    if not set(word["sort"]) <= SORTS:
        bad.append(f"sort should be some of {sorted(SORTS)}")
    # each rule in the database that bears on it and needs a person's judgment
    answers, bears = word.get("rules", {}), {a["id"]: a["says"] for a in asks(word)}
    for k, says in bears.items():
        if (answers.get(k) or {}).get("answer") not in ("used", "possible", "no") or not answers[k].get("text"):
            bad.append(f"rule not answered: {says} ({k})")
        else:
            need(f"rule {k}", answers[k].get("cite"))
    bad.extend(f"rule {k} doesn't bear on this word" for k in answers if k not in bears)
    # Catawba is another nation's language: a word that is only theirs is held back, never offered as Woccon
    if same_as_catawba(word):
        if not (word.get("same_as_catawba") or {}).get("text"):
            bad.append("this is the Catawba word unchanged: say why no rule changes it and what else could be used (same_as_catawba)")
        else:
            need("same_as_catawba", word["same_as_catawba"].get("cite"))
        way = (word.get("same_as_catawba") or {}).get("instead")
        if not way or not (isinstance(way, dict) and way.get("none") or way in [w["id"] for w in words() if w["kind"] == "newly built"]):
            bad.append("held back with no other way offered: name the newly built word, or say why there is none (same_as_catawba.instead)")
    elif word.get("same_as_catawba"):
        bad.append("same_as_catawba is filled in, but the word is not the Catawba one")
    # a newly built word: Woccon pieces only, a cited pattern, and the first route tried
    if word["kind"] == "newly built":
        if any(p["from"] == "catawba" for p in word["parts"]):
            bad.append("a newly built word may borrow a pattern from Catawba, never a word")
        for k, says in (("tried", "say what working back from Catawba gave first"), ("woccon_pattern", "say what the approved rules, Lawson's own compounds and phrases, and the community lists show about joining these pieces, even if it is nothing"),
                        ("catawba_pattern", "say whether Catawba agrees, only after the Woccon evidence")):
            if not (word.get(k) or {}).get("text"):
                bad.append(f"{k} is missing: {says}")
            else:
                need(k, word[k].get("cite"))
        own = {c.split(":")[0] for c in (word.get("woccon_pattern") or {}).get("cite", [])}
        if not own or own - WOCCON:
            bad.append("woccon_pattern must rest on Woccon sources only: " + ", ".join(sorted(WOCCON)))
        o = word.get("order") or {}
        if o.get("first") not in FIRST or not o.get("text"):
            bad.append(f"order is missing: say what stands first ({', '.join(sorted(FIRST))}) and why")
        else:
            need("order", o.get("cite"))
            if o["first"] in ("owner", "describing word") and "fecher2026:list" not in o.get("cite", []):
                bad.append("order: the community puts the main word first, so say what its order would give (fecher2026:list)")
    elif not word.get("same_as_catawba"):
        o = word.get("built_instead") or {}
        if not o.get("text"):
            bad.append("built_instead is missing: say what building it from Woccon pieces would give, or why that can't be done")
        else:
            need("built_instead", o.get("cite"))
            if {c.split(":")[0] for c in o.get("cite", [])} - WOCCON:
                bad.append("built_instead must rest on Woccon sources only: " + ", ".join(sorted(WOCCON)))
    # nothing the lookup finds may be passed over in silence
    if not (word.get("lookup") or {}).get("meaning"):
        bad.append("lookup is missing: say which meanings to look up (woccon_reconstruction.evidence)")
    else:
        from woccon_reconstruction import evidence
        bad.extend(f"not used and no reason given: {what} ({i})" for i, what in evidence.unanswered(word).items())
    for c in word.get("considered", []):
        if not c.get("text") or not c.get("ids"):
            bad.append("considered: each line needs ids and a reason")
        need(f"considered: {(c.get('text') or '')[:40]}", c.get("cite"))
    # Woccon already has it
    same = [e for e in d["lexicon"] if flat(e["english"]) == flat(word["gloss"])]
    if same:
        bad.append(f"Woccon already has a word for this: {', '.join(sorted({e['woccon'] for e in same}))}")
    from woccon_reconstruction.evidence import community
    theirs = [w["woccon"] for w in community() if flat(word["gloss"]) in {flat(x) for x in [w["english"], *re.split(r"[,(]", w["english"])]}]
    if theirs:
        bad.append(f"the community has already made a word for this: {', '.join(theirs)}")
    # the locked test words must stay unseen
    text = json.dumps(word, ensure_ascii=False)
    for i in d["locked"]:
        s = d["sets"].get(i)
        if s and (i in text or re.search(rf"\b{re.escape(s['lawson_form'])}\b", text) or flat(s["gloss"]) == flat(word["gloss"])):
            bad.append(f"touches a locked test word ({i})")
    # each sound
    for p in word["parts"]:
        where = f"part {p.get('form')}"
        if p["from"] == "woccon":
            s = d["sets"].get(p.get("id"))
            if not s or plain(p["form"]) not in plain(s["woccon_reconstituted"]):
                bad.append(f"{where}: not found in the recorded word {p.get('id')}")
                continue
        if p["from"] == "list" and not any(e["woccon"] == p["form"] and flat(e["english"]) == flat(p["meaning"]) for e in d["lexicon"]):
            bad.append(f"{where}: not in the word list as {p.get('meaning')!r}")
        need(where, p.get("cite"))
        for i, s in enumerate(slots(p)):
            if s.options == [" "]:
                continue
            if not s.why:
                bad.append(f"{where}, sound {i + 1} ({s.options[0]}): no reason given, or no approved rule covers it")
            need(f"{where}, sound {i + 1} ({s.options[0]})", s.cite)
            if s.warn:
                need(f"{where}, before sound {i + 1}", s.warn_cite)
    # each spelling and each claim
    for r in word["records"]:
        need(f"record {r.get('form')}", r.get("cite"))
        if r.get("checked") not in CHECKED:
            bad.append(f"record {r.get('form')}: say how it was checked")
        if not r.get("who"):
            bad.append(f"record {r.get('form')}: say who wrote it down")
    if all(r.get("checked") == "second-hand" for r in word["records"]):
        bad.append("every record is second-hand")
    for k in ("summary", "siouan"):
        need(k, word[k].get("cite"))
    for k in ("for", "against"):
        for x in word[k]:
            need(f"{k}: {x.get('text', '')[:40]}", x.get("cite"))
    if word.get("lower"):
        need("lower", word["lower"].get("cite"))
    return bad


def build(word):
    bad = check(word)
    if bad:
        raise ValueError(f"{word.get('gloss')}: " + "; ".join(bad))
    rows, form = [], []
    for p in word["parts"]:
        ss = slots(p)
        rows.append((p, [(s, tally(s)) for s in ss]))
        form.append("".join(s.options[0] for s in ss) + ("" if p.get("joined") else " "))
    return {"word": word, "form": u.normalize("NFC", "".join(form).strip()), "parts": rows, "rating": rating(word), "held": same_as_catawba(word)}


def words():
    return json.loads(WORDS.read_text(encoding="utf-8"))["words"]
