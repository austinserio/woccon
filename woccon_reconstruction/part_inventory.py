"""Every Woccon word part we can name, how firmly it is known, and where the unexplained words might hold one.

    python -m woccon_reconstruction.part_inventory          # the parts by standing, then the search of the unexplained words
    python -m woccon_reconstruction.part_inventory --check  # each rule, word and spelling named in part_inventory.json is real

Standing is counted, not typed: `two or more words` (scholars find it in at least two Lawson words), `one word`, `community`
(only the community list or guide has it). The search asks whether a word's opening or ending could be a known part as Lawson would have
written it (lawson_spelling.py), and how often made-up words of the same lengths would do as well. A match is a place to look. It is
not evidence until the meaning fits and a person agrees.
"""
from __future__ import annotations

import collections
import functools
import random
import sys

from woccon_reconstruction import evidence as ev, lawson_spelling as ls, rule_base, word_parts as wp

FILE = ev.LANG / "part_inventory.json"


def parts():
    return ev.read(FILE)["parts"]


ABOUT_PARTS = {"made_thing", "family_word", "from_verb", "wood_piece", "pieces", "repeated", "sentence_ending", "number"}     # groups in rule_use.json


def missing_rules():
    """Approved rules about word parts, endings, joining or numbers that the inventory doesn't use or name a reason for leaving out."""
    d = ev.read(FILE)
    have = {r for x in d["parts"] + d["joining"] for r in x["rules"]} | set(d["left_out"])
    want = {r for a in rule_base.use()["ask"] if a["id"] in ABOUT_PARTS for r in a["rules"]} | {r for r in rule_base.rules() if r.startswith(("section_morphology", "section_syntax", "section_numeral"))}
    return sorted(want - have)


def standing(p):
    n = len(p["words"])
    return "two or more words" if n > 1 else "one word" if n else "community"


def cites(p):
    known = {ev.bare(w["lawson"]): w["cite"] for w in ev.read(ev.LANG / "word_parts.json")["words"]}
    return sorted({c for w in p["words"] for c in known.get(ev.bare(w), [])})


def problems():
    words = {ev.bare(f): g for f, g, _ in ev.woccon()} | {ev.bare(s["lawson_form"]): s["gloss"] for s in ev._sets() if s.get("lawson_form")} | {k: w["gloss"] for k, w in wp.published().items()}
    out = [f"approved rule {r} is about word parts and isn't in the inventory" for r in missing_rules()]
    out += [f"no rule {r}" for j in ev.read(FILE)["joining"] for r in j["rules"] if r not in rule_base.rules()]
    for p in parts():
        name = f"{p['piece']} ‘{p['means']}’"
        out += [f"{name}: no rule {r}" for r in p["rules"] if r not in rule_base.rules()]
        for w, x in p["words"].items():
            if ev.bare(w) not in words:
                out.append(f"{name}: {w} is not a recorded word")
            elif ev.hidden(w, words[ev.bare(w)]):
                out.append(f"{name}: {w} is held back for the test")
            elif ev.bare(x) not in ev.bare(w):
                out.append(f"{name}: {x} is not in {w}")
        if p["use"] == "no" and not p.get("note"):
            out.append(f"{name}: not used for building, and no note says why")
        if not (p["rules"] or p["community"] or cites(p)):
            out.append(f"{name}: nothing stands behind it")
    return out


@functools.lru_cache(None)
def _spellings():
    """{(place, letters brought together, letter at the join): parts}, for every spelling Lawson or the community list is known to use, two letters or more."""
    out = {}
    for i, p in enumerate(parts()):
        for x in [*p["words"].values(), *p["community"].replace(",", "/").split("/")]:
            x = ls.letters(x)
            if len(x) > 1:
                if p["kind"] != "ending":
                    out.setdefault(("opens", _skeleton(x), x[-1]), []).append(i)
                if p["kind"] != "opening":
                    out.setdefault(("closes", _skeleton(x), x[0]), []).append(i)
    return out


@functools.lru_cache(None)
def _skeleton(x):
    """Letters he used for the same sounds brought together: c k q, doubled letters, e and i, o oo and u, au and a."""
    x = x[:-1] if len(x) > 2 and x[-1] == "h" else x        # a last h is silent
    for a, b in (("augh", "u"), ("au", "a"), ("oo", "u"), ("ou", "u"), ("ee", "i"), ("ie", "i"), ("ea", "e"), ("ck", "k"), ("qu", "ku"), ("sh", "s"), ("ch", "č"), ("th", "t")):
        x = x.replace(a, b)
    x = "".join({"c": "k", "q": "k", "o": "u", "e": "i"}.get(c, c) for c in x)
    return "".join(c for i, c in enumerate(x) if not i or c != x[i - 1])


def found(word):
    """[(place, part, letters)] for a word: parts whose known spelling opens or closes it, vowels allowed to vary as his do."""
    w, out, S = ls.letters(word), set(), _spellings()
    for k in range(2, len(w) + 1):
        out |= {("opens" if k < len(w) else "whole", i, w[:k]) for i in S.get(("opens", _skeleton(w[:k]), w[k - 1]), ())}
        out |= {("closes" if k < len(w) else "whole", i, w[-k:]) for i in S.get(("closes", _skeleton(w[-k:]), w[-k]), ())}
    return sorted(out, key=lambda r: (r[0], -len(r[2]), r[1]))


def luck(rounds=300):
    """(words with a known part, words covered end to end) for the unexplained words, and the average for made-up words of the same lengths."""
    words = [ls.letters(f) for f, _ in wp.unexplained()]
    after = collections.defaultdict(list)
    for w in wp.lawson():
        for a, b in zip("^" + w, w):
            after[a].append(b)
    rng = random.Random(1709)

    def fake(n):
        w = rng.choice(after["^"])
        while len(w) < n:
            w += rng.choice(after[w[-1]] or after["^"])
        return w

    def score(ws):
        any_, full = 0, 0
        for w in ws:
            f = found(w)
            any_ += any(len(x) > 2 for _, _, x in f)
            full += any(a == "whole" for a, _, _ in f) or any(len(x) + len(y) == len(w) for a, _, x in f if a == "opens" for b, _, y in f if b == "closes")
        return any_, full
    real = score(words)
    runs = [score([fake(len(w)) for w in words]) for _ in range(rounds)]
    return real, tuple(sum(r[i] for r in runs) / rounds for i in (0, 1)), tuple(sum(r[i] >= real[i] for r in runs) / rounds for i in (0, 1))


if __name__ == "__main__":
    bad = problems()
    print("\n".join(bad) or "every rule, word and spelling checks out")
    if "--check" in sys.argv:
        raise SystemExit(bool(bad))
    P = parts()
    for s in ("two or more words", "one word", "community"):
        got = [p for p in P if standing(p) == s]
        print(f"\n{s}: {len(got)}")
        for p in got:
            print(f"  {p['piece']} ‘{p['means']}’ ({p['kind']}{'' if p['use'] == 'yes' else ', not for building'})  {', '.join(p['words']) or p['community']}  [{len(p['rules'])} rules; {', '.join(cites(p))}]")
    print("\nHow parts join")
    for j in ev.read(FILE)["joining"]:
        print(f"  {j['says']} [{', '.join(j['rules'])}]")
    print("\nUnexplained words that open or close like a known part")
    for f, g in wp.unexplained():
        hits = found(f)
        if any(len(x) > 2 or a == "whole" for a, _, x in hits):
            print(f"  {f} ‘{g}’: " + "; ".join(f"{a} with {x} = {P[i]['piece']} ‘{P[i]['means']}’" for a, i, x in hits if len(x) > 2 or a == "whole"))
    real, mean, odds = luck()
    print(f"\nwith a part of three letters or more: {real[0]}, made-up words {mean[0]:.1f} (as many in {odds[0]:.0%} of lists); covered end to end: {real[1]}, made-up {mean[1]:.1f} ({odds[1]:.0%})")
