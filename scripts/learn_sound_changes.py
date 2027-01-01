#!/usr/bin/env python3
"""Learn Catawba -> Woccon sound changes from known word pairs, and test them on words held back.

    python scripts/learn_sound_changes.py            # writes data/sound_changes.json, changes no rules

Differences from the registry's counts (woccon_reconstruction/recurrence.py): a pair counts for a
change only if its own two forms show it, never because a rule was applied to it; pairs that show the
opposite count against it; and each change is compared with what shuffled pairs give by luck.
Test: each word is guessed from changes learned without it (and without other pairs of the same Lawson
word or the same Catawba form). "Strong" was fixed before looking at results: every sound has at least
MIN_WORDS other words behind it, and at least MIN_SHARE of them agree.
The locked test words are dropped on loading and never used.

Limits: the Woccon side is Rudes' reconstituted form, which he worked out partly from Catawba, so the
scores are, if anything, too kind. Stress and vowel length are ignored; nasal vowels are kept.
"""
from __future__ import annotations

import collections
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MIN_WORDS, MIN_SHARE = 3, 0.8
SHUFFLES = 1000
OUT = ROOT / "data/sound_changes.json"
VOWELS = set("aeiou")
KIND = {**{c: "lab" for c in "pbmw"}, **{c: "cor" for c in "tdsnrlčšy"}, **{c: "dor" for c in "kgh?"}}


def sounds(form):
    """Sounds in order: base letter, plus the nasal hook if it has one."""
    form = re.sub(r"\([^)]*\)", "", form or "").lower().replace("ʔ", "?")
    out = []
    for ch in unicodedata.normalize("NFD", form):
        if ch in "\u0328" and out:
            out[-1] += ch
        elif ch == "\u030c" and out:
            out[-1] = {"c": "č", "s": "š"}.get(out[-1], out[-1])
        elif ch.isalpha() or ch == "?":
            out.append(ch)
    return tuple(unicodedata.normalize("NFC", s) for s in out)


def base(s):
    return unicodedata.normalize("NFD", s)[0] if s not in ("č", "š") else s


def cost(c, w):
    if c == w:
        return 0.0
    cv, wv = base(c) in VOWELS, base(w) in VOWELS
    if cv != wv:
        return 2.5
    if cv:
        return 0.3 if base(c) == base(w) else 0.7
    return 0.7 if KIND.get(base(c)) == KIND.get(base(w)) else 1.1


def align(c, w, memo={}):
    """[(catawba sound or '', woccon sound or '', place)] at the lowest total cost."""
    if (c, w) in memo:
        return memo[c, w]
    n, m = len(c), len(w)
    D = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i or j:
                D[i][j] = min(([D[i - 1][j] + 1] if i else []) + ([D[i][j - 1] + 1] if j else [])
                              + ([D[i - 1][j - 1] + cost(c[i - 1], w[j - 1])] if i and j else []))
    out, i, j = [], n, m
    while i or j:
        if i and j and abs(D[i][j] - D[i - 1][j - 1] - cost(c[i - 1], w[j - 1])) < 1e-9:
            i, j = i - 1, j - 1
            out.append((c[i], w[j], i))
        elif i and abs(D[i][j] - D[i - 1][j] - 1) < 1e-9:
            i -= 1
            out.append((c[i], "", i))
        else:
            j -= 1
            out.append(("", w[j], i))
    memo[c, w] = out[::-1]
    return memo[c, w]


def place(i, n):
    return "start" if i == 0 else "end" if i == n - 1 else "middle"


def evidence(pairs):
    """{(sound, place or 'any'): {outcome: set of pair ids}}; an added sound is filed under ('+', place)."""
    ev = collections.defaultdict(lambda: collections.defaultdict(set))
    for p in pairs:
        n = len(p["c"])
        al = align(p["c"], p["w"])
        for c, w, i in al:
            if c:
                for pl in (place(i, n), "any"):
                    ev[c, pl][w].add(p["id"])
        front = "".join(w for c, w, i in al if not c and i == 0)
        back = "".join(w for c, w, i in al if not c and i == n)
        ev["+", "start-V" if base(p["c"][0]) in VOWELS else "start-C"][front].add(p["id"])
        ev["+", "end"][back].add(p["id"])
    return ev


def outcome(ev, key):
    got = ev.get(key)
    if not got:
        return None, 0, 0
    best = max(got, key=lambda o: (len(got[o]), o == key[0], o))
    return best, len(got[best]), len(set().union(*got.values()))


def guess(c, ev):
    """(woccon guess, strong?, [(sound, outcome, agree, seen)])."""
    why, out, n = [], [], len(c)

    def step(sound, keys):
        for k in keys:
            o, a, t = outcome(ev, k)
            if t >= MIN_WORDS:
                break
        else:
            o, a, t = outcome(ev, keys[-1])
        if o is None:
            o = "" if sound == "+" else sound
        why.append((sound, o, a, t))
        out.append(o)

    step("+", [("+", "start-V" if base(c[0]) in VOWELS else "start-C")])
    for i, s in enumerate(c):
        step(s, [(s, place(i, n)), (s, "any")])
    step("+", [("+", "end")])
    return "".join(out), all(t >= MIN_WORDS and a / t >= MIN_SHARE for _, _, a, t in why), why


def load():
    split = json.loads((ROOT / "data/lawson_holdout_split.json").read_text())
    locked = set(split["test_ids"])
    seed = {s["id"]: s for s in json.loads((ROOT / "woccon_language/cognate_sets/rudes_carter_seed.json").read_text())["sets"]}
    pairs, left_out = [], collections.Counter()
    for it in split["items"]:
        if it["cognate_id"] in locked:
            continue
        s = seed[it["cognate_id"]]
        if it["evidence_tier"] != "certain":
            left_out["scholars not certain"] += 1
        elif s.get("possible_loan"):
            left_out["possible loan"] += 1
        elif it["projectability"] not in ("simple", "affixed", "broken"):
            left_out["compound or fragment (only part of the word is shared)"] += 1
        else:
            pairs.append({"id": s["id"], "gloss": s["gloss"], "lawson": s["lawson_form"], "W": s["woccon_reconstituted"], "C": s["catawba_form"],
                          "w": sounds(s["woccon_reconstituted"]), "c": sounds(s["catawba_form"])})
    return pairs, left_out


def changes(pairs):
    """{(from, to, place): number of words showing it}, real changes only."""
    return {(k[0], o, k[1]): len(ids) for k, outs in evidence(pairs).items() for o, ids in outs.items()
            if (o if k[0] == "+" else o != k[0])}


def main():
    pairs, left_out = load()
    ev, real = evidence(pairs), changes(pairs)
    rng, luck, best_luck = random.Random(28), collections.Counter(), []
    for _ in range(SHUFFLES):
        ws = [p["w"] for p in pairs]
        rng.shuffle(ws)
        ch = changes([{**p, "w": w} for p, w in zip(pairs, ws)])
        for k, n in real.items():
            luck[k] += ch.get(k, 0) >= n
        best_luck.append(sum(n >= 2 for n in ch.values()))
    table = []
    for (c, w, pl), n in real.items():
        seen = len(set().union(*ev[c, pl].values()))
        table.append({"catawba": c, "woccon": w or "(dropped)", "place": pl, "words": n, "of": seen, "luck": round((luck[c, w, pl] + 1) / (SHUFFLES + 1), 3),
                      "examples": [p["gloss"] for p in pairs if p["id"] in ev[c, pl][w]]})
    table.sort(key=lambda r: (-r["words"], r["luck"]))

    rows = []
    for p in pairs:
        rest = [q for q in pairs if q["id"] != p["id"] and q["lawson"] != p["lawson"] and q["c"] != p["c"]]
        g, strong, why = guess(p["c"], evidence(rest))
        w, c = "".join(p["w"]), "".join(p["c"])
        rows.append({"gloss": p["gloss"], "catawba": c, "woccon": w, "guess": g, "strong": strong, "right": g == w, "copy_right": c == w, "changed": g != c, "why": why})
    tally = lambda rs: {"words": len(rs), "right": sum(r["right"] for r in rs), "copying_catawba_right": sum(r["copy_right"] for r in rs)}
    summary = {"pairs_used": len(pairs), "left_out": dict(left_out), "all": tally(rows), "strong": tally([r for r in rows if r["strong"]]),
               "guess_differs_from_catawba": tally([r for r in rows if r["changed"]]),
               "changes_seen_once": sum(r["words"] == 1 for r in table if r["place"] != "any"),
               "changes_seen_twice_or_more": sum(r["words"] >= 2 for r in table if r["place"] != "any")}
    OUT.write_text(json.dumps({"summary": summary, "changes": table, "test": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    print("\nchanges in 2+ words (luck = how often shuffled pairs show it as often)")
    for r in table:
        if r["words"] >= 2:
            print(f"  {r['catawba']} -> {r['woccon']:10} {r['place']:8} {r['words']} of {r['of']:<3} luck {r['luck']:<6} {', '.join(r['examples'])}")
    print("\nheld-back test")
    for r in rows:
        print(f"  {'STRONG' if r['strong'] else '      '} {'ok ' if r['right'] else 'no '} {r['gloss'][:18]:18} {r['catawba']:12} guess {r['guess']:12} actual {r['woccon']}")


if __name__ == "__main__":
    main()
