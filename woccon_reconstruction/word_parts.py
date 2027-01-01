"""Lawson's words and the pieces they are made of.

    python -m woccon_reconstruction.word_parts          # what is explained, what isn't, and which openings and endings recur
    python -m woccon_reconstruction.word_parts yen      # every Lawson word with this piece

Divisions scholars have published are in woccon_language/word_parts.json, with pages. This adds one measurement: how many of
Lawson's words share an opening or an ending, against how many would by luck. Luck is 1,000 made-up word lists of the
same size and word lengths, whose letters follow each other as often as they do in Lawson's own spelling. A piece that
recurs isn't yet a prefix or an ending: the words that share it must also share some meaning, and a person judges that.
Words held back for the test are left out.
"""
from __future__ import annotations

import bisect
import collections
import functools
import math
import random
import re
import sys

from woccon_reconstruction import evidence as ev

LUCK = 1000


@functools.lru_cache(None)
def published():
    return {ev.bare(w["lawson"]): w for w in ev.read(ev.LANG / "word_parts.json")["words"]}


def leads():
    return ev.read(ev.LANG / "word_parts.json")["leads"]


@functools.lru_cache(None)
def lawson():
    """{plain spelling: (Lawson's spelling, meaning)}, each word once: where the lists hold an old misprint beside the
    corrected word, only the spelling the scholars use is kept."""
    best = {ev.bare(s["lawson_form"]) for s in ev._sets()} | set(published())
    out = {}
    for f, g, who in sorted(ev.woccon(), key=lambda r: ev.bare(r[0]) not in best):
        twin = ev.bare(f) not in best and any(set(ev.terms(g)) & set(ev.terms(h)) and ev.unlike(f, e) < .5 for e, h in out.values())
        if who == "Lawson" and ev.bare(f) not in out and not twin:
            out[ev.bare(f)] = (f, g)
    for p in ev.read(ev.LANG / "word_parts.json")["printed"]["words"]:          # what the 1709 page has, where our lists differ
        f, g = out.pop(ev.bare(p["ours"]), (None, None))
        if f and not p.get("leave_out"):
            out[ev.bare(p["printed"])] = (p["printed"], g)
    return out


def unexplained():
    """Words nobody has divided or matched: no published parts, no cognate given by Rudes, and not in `matched`."""
    known = set(published()) | {ev.bare(m["lawson"]) for m in ev.read(ev.LANG / "word_parts.json")["matched"]} | {ev.bare(s["lawson_form"]) for s in ev._sets() if s.get("catawba_form") or s.get("proto_siouan")}
    return [v for k, v in lawson().items() if k not in known]


def having(piece, where="either"):
    p = ev.bare(piece)
    return [v for k, v in lawson().items() if k != p and ((where != "end" and k.startswith(p)) or (where != "start" and k.endswith(p)))]


def _count(words, sizes=(2, 3, 4)):
    n = collections.Counter()
    for w in words:
        for k in sizes:
            if len(w) > k + 1:
                n["start", w[:k]] += 1
                n["end", w[-k:]] += 1
    return n


def _odds(n, mean):
    """How likely n or more is when luck averages `mean` (Poisson)."""
    return max(0.0, 1 - sum(math.exp(-mean) * mean ** k / math.factorial(k) for k in range(n)))


@functools.lru_cache(None)
def recurring(least=3):
    """[(where, piece, words that have it, mean by luck, how many pieces this surprising luck alone turns up in a whole list)],
    most surprising first. The last number allows for having looked at every piece: 0.05 is strong, 1 or more is nothing."""
    words = sorted(lawson())
    after = collections.defaultdict(list)
    for w in words:
        for a, b in zip("^" + w, w):
            after[a].append(b)
    rng = random.Random(1709)

    def fake(n):
        w = rng.choice(after["^"])
        while len(w) < n:
            w += rng.choice(after[w[-1]] or after["^"])
        return w
    runs = [_count([fake(len(w)) for w in words]) for _ in range(LUCK)]
    mean = collections.Counter()
    for c in runs:
        mean.update(c)
    odds = lambda k, n: _odds(n, max(mean[k], .5) / LUCK)
    luck = sorted(odds(k, n) for c in runs for k, n in c.items() if n >= least)
    rows = [(w, p, n, mean[w, p] / LUCK, bisect.bisect_right(luck, odds((w, p), n)) / LUCK) for (w, p), n in _count(words).items() if n >= least]
    return sorted(rows, key=lambda r: (r[4], -r[2]))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for f, g in having(sys.argv[1]):
            w = published().get(ev.bare(f))
            print(f"{f} ‘{g}’", "= " + " + ".join(f"{x['form']} ‘{x['means']}’" for x in w["parts"]) if w else "(no published parts)")
    else:
        U = unexplained()
        print(f"{len(lawson())} words compared; {len(published())} divided by a scholar; {len(U)} with no match and no division:")
        print("; ".join(f"{f} ‘{g}’" for f, g in U))
        print("\nPieces that recur (where, piece, words, words by luck, how many this striking a made-up list turns up):")
        for w, p, n, m, q in recurring():
            if q < 1:
                print(f"  {w:5} {p:5} {n:2}  by luck {m:4.2f}  {q:.3f}  " + ", ".join(f"{f} ‘{g}’" for f, g in having(p, w)))
