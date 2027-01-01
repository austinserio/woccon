#!/usr/bin/env python3
"""Do Lawson's unexplained words match any Catawba or Siouan word of the same meaning, better than luck would?

    python scripts/unexplained_words.py            # the whole check, about a minute
    python scripts/unexplained_words.py --all      # with the best form for every word

For each word nobody has divided or matched, it finds the nearest-sounding form among those with the same meaning, and says how many
that near luck would give ("by luck" 0.1: one time in ten). Then it hands the meanings out at random 400 times and counts again, because
with 50 words tried some near forms always turn up. The same is done for words scholars have already matched, to show the check can see a
real match. Run it again when new Catawba forms come in (Siebert's cards above all): that is when a word might stop looking like luck.
It finds places to look. Nothing here is evidence for a word, and words held back for the test are left out.
"""
import bisect
import random
import re
import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from woccon_reconstruction import evidence as ev, word_parts as wp  # noqa: E402

# Lawson's gloss in the words a Catawba source would use, from a list written before any match was seen ('male' for buck was moved up from the longer
# version of that list afterwards). A word not listed here is asked under its own gloss.
ASK = {"ishewounaup": ["cubit", "arm"], "tontaunete": ["lazy", "slow"], "trauhe": ["rope", "string"], "nonnupper": ["drunk", "crazy"], "monwittetau": ["alligator"],
       "sauhau": ["alone", "leave"], "tauuntawinnik": ["axe", "hatchet"], "ekoocromon": ["bag", "sack"], "rookau": ["male", "deer"], "yuppamei": ["go", "leave"],
       "tsaure": ["clam", "shell"], "rummissau": ["coat", "shirt"], "nappinjure": ["cow", "buffalo"], "wunneau": ["crab", "crayfish"], "waukhaway": ["day", "sun"],
       "rauhau": ["skin", "hide"], "pautyau": ["fart", "wind"], "soppe": ["feather", "wing"], "weetipsa": ["fish", "spear"], "matteer": ["flint", "stone"],
       "itto": ["moss", "green"], "wittape": ["gun", "shoot"], "noonkosso": ["gun", "shoot"], "nimmia": ["hickory", "nut"], "roocauwa": ["hominy", "corn"],
       "tontarinte": ["how many", "how"], "acummato": ["remember", "think"], "nauhouhooreene": ["sell", "buy"], "wottiyau": ["harp", "sing"], "sek": ["pine", "torch"],
       "roccheha": ["angry", "mad"], "rockcumne": ["mad", "angry"], "yantoha": ["night", "dark"], "miyau": ["pestle", "pound"], "weekwonne": ["reed", "cane"],
       "tockoor": ["scissors", "tongs"], "taccapitteneer": ["shirt", "coat"], "weekessoo": ["shoe"], "week": ["shot", "bullet"], "pulawa": ["dung", "excrement"],
       "tauhhe": ["fox"], "kittape": ["tomorrow", "morning"], "wee": ["knife"], "cotsau": ["spoon"]}
EAR = {"lieber1858", "gallatin1836", "mills1826", "barton1798", "dutta_kaufman2020"}        # English-ear spellings: a second guess on top of Lawson's


def pool():
    rows = [("Catawba", f, g, f"{k}:{pg or 'page not noted'}") for f, g, k, pg, _ in ev.catawba() if k not in EAR and " " not in f.strip()]
    rows += [(ev.PROTO.get(l, l), f, g, f"csd2015:entry {n}") for n, (g, forms) in ev.siouan().items() for l, f in forms.items() if "*" in f and "[" not in f]
    out = {}
    for r in rows:
        if len(ev._segs(r[1])) > 1:
            out.setdefault((ev._segs(r[1]), r[2]), r)
    return list(out.values())


P = pool()
near = lambda asks: [i for i, r in enumerate(P) if any(ev._near(r[2], ev.terms(m)) == 2 for m in asks)]


def shares(word):
    """For every form: what share of all forms sounds at least as much like the word."""
    d = [ev.unlike(word, r[1], inside=True) for r in P]
    s = sorted(d)
    return [bisect.bisect_right(s, x) / len(s) for x in d]


def best(row, idx):
    i = min(idx, key=lambda i: row[i], default=None)
    return (9, None) if i is None else (row[i] * len(idx), i)


def report(name, rows, idx):
    n, rng, cuts = len(rows), random.Random(1709), (.05, .1, .3)
    count = lambda order: [sum(best(r, idx[j])[0] <= c for r, j in zip(rows, order)) for c in cuts]
    real, sims = count(range(n)), []
    for _ in range(400):
        order = list(range(n))
        rng.shuffle(order)
        sims.append(count(order))
    print(f"{name}: {n} words, {sum(bool(i) for i in idx)} with a form of the same meaning to compare")
    for k, c in enumerate(cuts):
        print(f"   nearer than luck {c}: {real[k]} words; {sum(s[k] for s in sims) / 400:.1f} when the meanings are shuffled; {100 * sum(s[k] >= real[k] for s in sims) / 400:.0f}% of shuffles do as well")


if __name__ == "__main__":
    U = wp.unexplained()
    K = list({ev.bare(s["lawson_form"]): (s["lawson_form"], s["gloss"]) for s in ev._sets()
              if s.get("evidence_tier") == "certain" and s.get("catawba_form") and s["id"] not in ev.locked()[0] and not ev.hidden(s["lawson_form"], s["gloss"])}.values())
    ui, ki = [near(ASK.get(ev.bare(f), [re.sub(r"^(an?|the) ", "", g.lower())])) for f, g in U], [near([g]) for _, g in K]
    with Pool() as p:
        A, B = p.map(shares, [f for f, _ in U], 1), p.map(shares, [f for f, _ in K], 1)
    report("Already matched by a scholar", B, ki)
    report("Unexplained", A, ui)
    print("\nNearest forms of the same meaning, unexplained words:")
    for (e, i), (f, g) in sorted(((best(a, x), w) for a, x, w in zip(A, ui, U)), key=lambda r: r[0][0]):
        if i is not None and (e <= .3 or "--all" in sys.argv):
            print(f"   by luck {e:4.2f}  {f} ‘{g}’ : {P[i][0]} {P[i][1]} ‘{P[i][2][:50]}’ [{P[i][3]}]")
