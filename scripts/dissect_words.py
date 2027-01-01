#!/usr/bin/env python3
"""Split Lawson's words into pieces and ask whether the pieces explain them better than luck would.

    python scripts/dissect_words.py                 # the check, then the best split of every unexplained word
    python scripts/dissect_words.py --siouan        # with Proto-Siouan and Southeastern roots as well
    python scripts/dissect_words.py --grammar       # with the Catawba prefixes and endings each meaning could take as well
    python scripts/dissect_words.py --word wittape  # the ten best splits of one word
    python scripts/dissect_words.py --json out.json

How it works
  1. What a thing may be named after. `woccon_language/naming_ideas.json` lists, for each of Lawson's meanings, words for the thing and 14
     things, actions and qualities its name might be built from. The list was written from the English meanings alone, by a reader who
     never saw the Woccon words, so it can't lean towards a match.
  2. The pieces. Catawba forms with exactly those meanings, brought forward to Woccon by the approved sound rules (open_forms.regenerate),
     Lawson's own other words, the parts scholars find in them (part_inventory.json), and the known endings and openings.
  3. The score. Each piece is laid against each stretch of the word with the key to Lawson's spelling (lawson_spelling). It earns how much
     better it explains those letters than Lawson's usual run of letters does, averaged over every record of that meaning and every meaning on
     the list. So records that agree strengthen each other, and a long list of tries costs. Letters no piece explains earn nothing. A word's own reading is left out of the key and its own division out of the pieces.
  4. Luck. The meanings are handed out at random and everything is scored again. Words scholars have already explained go through the same
     mill, to show the check can see a real division.

With --grammar, `woccon_language/affix_ideas.json` adds prefixes and endings from the Catawba grammar list. Which of them each meaning could take was
also written from the English alone. The more a meaning could take, the more each one is charged. The rules for reading the result are in that file and
were written before the first run.

It finds places to look. A split is a lead until its pages are read and people agree. Words held back for the test are left out.
"""
from __future__ import annotations

import argparse
import collections
import functools
import json
import math
import re
import sys
import unicodedata as u
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from woccon_reconstruction import evidence as ev, lawson_spelling as ls, open_forms as of, part_inventory as pi, word_parts as wp  # noqa: E402

IDEAS, AFFIXES = ev.LANG / "naming_ideas.json", ev.LANG / "affix_ideas.json"
EAR = {"lieber1858", "gallatin1836", "mills1826", "barton1798", "dutta_kaufman2020"}      # English-ear spellings
SECOND, NO_VOWEL, BIG = .4, .8, 1e6      # a rule's second choice; a vowel the rules say may be missing; impossible
SPAN, GRAMMAR = 5, math.log(12)          # letters one sound may take; the charge for an ending or opening, of which there are about a dozen
SHUFFLES = 2000
PLAIN = str.maketrans({"ə": "@", "ʌ": "@", "ᴀ": "@", "ᵊ": "", "ᵃ": "", "ɑ": "a", "ɐ": "a", "æ": "a", "ɔ": "o", "ɛ": "e", "ɪ": "i", "ɩ": "i", "ʊ": "u", "ŋ": "n", "ɣ": "k", "ʾ": "ʔ", "ʿ": "h", "’": "ʔ",
                       "‘": "h", "'": "ʔ", "?": "ʔ", "ⁿ": "\u0328", "ʰ": "h", "ᵘ": "", "š": "s", "z": "s", "x": "h", "g": "k", "j": "č", ":": "·", "•": "·", "̱": ""})
ENDINGS = re.compile(r"(ʔ?hi·?re·?|i·?re·?|re·?|ʔ)$")           # statement endings and the last catch, which Woccon needn't share
KNOWN = {"s": ("s",), "k": ("k",), "o": ("a", "u"), "@": ("a", "i", "u", "e")}


# ---- forms as rows of sounds, each a tuple of (Woccon sound, charge)
def _slot(options, charge=0.0):
    out = {}
    for n, o in enumerate(options):
        for x in KNOWN.get(o[:1], (o,)) if o[:1] in "o@" else (o,):
            x = ls.plain(u.normalize("NFC", x)) + ("\u0328" if "\u0328" in u.normalize("NFD", x) else "")
            x = {"b": "p", "d": "t", "c": "č", "?": "ʔ"}.get(x, x)
            if ls.plain(x) in ls.MAY:
                out.setdefault(u.normalize("NFC", x), charge + (SECOND if n else 0))
    return tuple(sorted(out.items()))


@functools.lru_cache(None)
def brought_forward(form, cut=True):
    """A Catawba form as rows of Woccon sounds, one with its endings and (if cut) one without; [] if it can't be read."""
    f = re.sub(r"\(.*?\)|\[.*?\]|[\"“”*†]", "", form.split(",")[0].split(";")[0].split("~")[0].split("/")[0]).strip().strip("-=.").lower()
    if not f or " " in f or re.search(r"[0-9.]", f):
        return []
    f = u.normalize("NFC", u.normalize("NFD", f).replace("\u0300", "").replace("\u0302", "").replace("\u0306", "").replace("\u0304", "")).translate(PLAIN)
    out = []
    for g in dict.fromkeys((f, ENDINGS.sub("", f)) if cut else (f,)):
        row = []
        for s in of.regenerate(g.replace("@", "a\u0308")):
            row += [((("", NO_VOWEL),) + _slot(("@",), NO_VOWEL))] if s.warn else []
            row.append(_slot(s.options))
        if len(row) > 1 and all(row):
            out.append(tuple(row))
    return out


def woccon_row(reading):
    return tuple(_slot((s,)) for s in ls.sounds(reading))


# ---- the words, and what each sound costs against each stretch of letters
class Words:
    def __init__(self, words, keys):
        self.words, self.keys, self.n = words, keys, max(map(len, words)) + 1
        self.table = functools.lru_cache(None)(self._table)

    def _table(self, sound):
        """[word, from, letters taken] -> cost of that sound being those letters."""
        t = np.full((len(self.words), self.n, SPAN + 1), BIG, np.float32)
        for a, (w, p) in enumerate(zip(self.words, self.keys)):
            for i in range(len(w) + 1):
                for k in range(0, min(SPAN, len(w) - i) + 1):
                    x = w[i:i + k]
                    if sound == "":
                        t[a, i, k] = 0 if not k else BIG
                    elif not k or ls._may(sound, x):
                        t[a, i, k] = ls._cost(p, sound, x)
        return t

    @functools.lru_cache(None)
    def slot(self, slot):
        return np.minimum.reduce([self.table(s) + c for s, c in slot])

    def step(self, state, slot):
        """state[word, from, to]: the cheapest way to lay the sounds so far on those letters."""
        t, out = self.slot(slot), np.full_like(state, BIG)
        for k in range(SPAN + 1):
            here = state[:, :, :self.n - k] + t[:, None, :self.n - k, k]
            np.minimum(out[:, :, k:], here, out=out[:, :, k:])
        return out

    def start(self):
        s = np.full((len(self.words), self.n, self.n), BIG, np.float32)
        s[:, range(self.n), range(self.n)] = 0
        return s


@functools.lru_cache(None)
def usual():
    """Lawson's usual run of letters: how likely each is after the one before."""
    c, one = collections.defaultdict(collections.Counter), collections.Counter()
    for w in wp.lawson():
        for a, b in zip("^" + w, w):
            c[a][b] += 1
            one[b] += 1
    n = sum(one.values())
    return lambda a, b: -math.log((c[a][b] + 3 * (one[b] + .5) / (n + 13)) / (sum(c[a].values()) + 3))


def background(words, size):
    b, f = np.zeros((len(words), size, size), np.float32), usual()
    for a, w in enumerate(words):
        run = [0.0]
        for x, y in zip("^" + w, w):
            run.append(run[-1] + f(x, y))
        for i in range(len(w) + 1):
            for j in range(i, len(w) + 1):
                b[a, i, j] = run[j] - run[i]
    return b


# ---- the pieces
def ideas():
    return ev.read(IDEAS)["meanings"]


def pieces(siouan=False, tables=False):
    """{form's rows of sounds: [(language, form, meaning, where, words it may not explain)]}, any meaning."""
    out = collections.defaultdict(list)
    for f, g, k, pg, _ in ev.catawba():
        if k not in EAR:
            rows = brought_forward(f)
            for r in rows:
                out[r].append(("Catawba", f, g, f"{k}:{pg or 'page not noted'}", (), 1 / len(rows)))
    for w, snd, g in ls.pairs():
        out[tuple(_slot((s,)) for s in snd)].append(("Woccon", w, g, "Lawson", (w,), 1.0))
    if tables:                                              # verb and owner forms that only the grammar tables give a meaning
        have = {ev.bare(f) for f, *_ in ev.catawba()}
        for t in ev.read(ev.LANG / "catawba_grammar" / "grammar.json")["paradigms"]:
            means = re.sub(r"\(.*?\)|, .*$", "", t["title"]).strip()
            for c in t["cells"]:
                for f in filter(None, (c["form"], c.get("second"))):
                    if means and c.get("source") not in EAR and ev.bare(f) not in have and not ev.hidden(f, means):
                        for r in brought_forward(f):
                            out[r].append(("Catawba", f, f"{means} ({c['cell']})", f"{c['source']}:{c['page']}, verb and owner tables", (), .5))
    done = {w for w, _, _ in ls.pairs()}
    for k, (f, g) in wp.lawson().items():                  # words nobody has read: the likeliest readings of the spelling
        if k not in done:
            for _, x in ls.read(f, keep=2):
                out[woccon_row(x)].append(("Woccon", f, g, "Lawson", (k,), .5))
    for p in pi.parts():
        if p["words"] and p["kind"] in ("root", "number"):
            own = tuple(ev.bare(w) for w in p["words"])
            out[woccon_row(p["piece"])].append(("Woccon", p["piece"], p["means"], "in " + ", ".join(p["words"]), own if len(own) == 1 else (), 1.0))
    if siouan:
        for n, (g, forms) in ev.siouan().items():
            for l in ("psi", "pse", "bi", "of", "tu"):
                f = forms.get(l, "")
                if f and "[" not in f:
                    for r in brought_forward(re.sub(r"^\W*[hw]?i-", "", f)):
                        out[r].append((ev.PROTO.get(l, {"bi": "Biloxi", "of": "Ofo", "tu": "Tutelo"}.get(l)), f, g, f"csd2015:entry {n}", (), 1.0))
    return {r: v for r, v in out.items() if 2 <= len(r) <= 9 and sum(all(x == "" or ls.plain(x) not in "hʔ" for x, _ in s) for s in r) > 1}


def grammar():
    return [(woccon_row(p["piece"]), p) for p in pi.parts() if p["words"] and p["kind"] in ("ending", "opening") and p["use"] == "yes"]


def affixes():
    """[(row of sounds, {id, side, does}, form)]: Catawba prefixes and endings, brought forward by the approved rules."""
    return [(r, a, f) for a in ev.read(AFFIXES)["affixes"] for f in a["forms"] for r in brought_forward(f, cut=False)]


# ---- scoring
def lay(W, rows):
    """{row of sounds: gain[word, from, to]}, sharing the work between rows that begin alike."""
    stack, last, bg = [W.start()], (), background(W.words, W.n)
    for r in sorted(rows):
        same = next((i for i, (a, b) in enumerate(zip(r, last)) if a != b), min(len(r), len(last)))
        del stack[same + 1:]
        for s in r[same:]:
            stack.append(W.step(stack[-1], s))
        last = r
        yield r, bg - stack[-1]


def meant(gloss, term):
    return ev._near(gloss, ev.terms(term)) == 2


class Run:
    def __init__(self, siouan=False, catawba_grammar=False):
        L = wp.lawson()
        self.names = list(L)
        self.gloss = [L[k][1] for k in self.names]
        unread = {ev.bare(f) for f, _ in wp.unexplained()}
        self.open = np.array([k in unread for k in self.names])
        words, base, every = [ls.letters(k) for k in self.names], ls.pairs(), {}
        for w in words:
            every[w] = ls.learn([r for r in base if r[0] != w]) if any(r[0] == w for r in base) else every.setdefault("", ls.learn(base))
        self.W = Words(words, [every[w] for w in words])
        self.ideas = ideas()
        self.asks = [[*self.ideas[g]["same"], *self.ideas[g]["pieces"]] for g in self.gloss]
        P, terms = pieces(siouan, catawba_grammar), sorted({t for a in self.asks for t in a})
        cut = {x[2]: {tuple(sorted(set(ev.terms(y)))) for y in [x[2], *re.split(r"[,;/(]", x[2])]} for v in P.values() for x in v}
        of_term = collections.defaultdict(list)
        for i, t in enumerate(terms):
            of_term[tuple(sorted(set(ev.terms(t))))].append(i)
        at = {w: a for a, w in enumerate(self.names)}
        n, size = len(words), self.W.n
        ends = np.array([len(w) for w in words])[:, None, None]
        root = np.arange(size)[None, None, :] - np.arange(size)[None, :, None] >= 2
        self.sum = np.zeros((len(terms), n, size, size), np.float32)          # weight of records x how much better they explain the letters
        self.seen = np.zeros((len(terms), n), np.float32)                     # weight of records that count for this word
        self.top = np.full((len(terms), n, size, size), -BIG, np.float32)     # the single best record, for showing
        self.which = np.full((len(terms), n, size, size), -1, np.int32)
        self.said, gram = [], {r: p for r, p in grammar()}
        self.gram = np.full((n, size, size), -BIG, np.float32)
        self.gram_is = np.full((n, size, size), -1, np.int32)
        for r, gain in lay(self.W, set(P) | set(gram)):
            if r in gram:
                p, own = gram[r], {ev.bare(w) for w in gram[r]["words"]}
                g = np.where(np.arange(size)[None, None, :] == ends if p["kind"] == "ending" else np.arange(size)[None, :, None] == 0, gain - GRAMMAR, -BIG)
                for w in own & set(at) if len(own) == 1 else ():
                    g[at[w]] = -BIG
                m = g > self.gram
                self.gram[m] = g[m]
                self.said.append([("Woccon", p["piece"], p["means"], "in " + ", ".join(p["words"]))])
                self.gram_is[m] = len(self.said) - 1
            for t in {t for x in P.get(r, ()) for c in cut[x[2]] for t in of_term.get(c, ())}:
                src = [x for x in P[r] if any(t in of_term.get(c, ()) for c in cut[x[2]])]
                weight = np.full(n, sum(x[5] for x in src), np.float32)
                for x in src:
                    for w in set(x[4]) & set(at):
                        weight[at[w]] -= x[5]
                self.seen[t] += weight
                g = np.where(root & (weight[:, None, None] > 0), gain, -BIG)
                self.sum[t] += weight[:, None, None] * np.exp(np.clip(g, -50, 50))
                m = g > self.top[t]
                self.top[t][m] = g[m]
                self.said.append(src)
                self.which[t][m] = len(self.said) - 1
        self.grams, self.grams_is = {}, {}                                     # openings and endings by meaning, once the Catawba ones are added
        if catawba_grammar:
            self.add_affixes(size, ends)
        idx = {t: i for i, t in enumerate(terms)}
        self.terms, mean = terms, self.sum / np.maximum(self.seen, 1e-6)[:, :, None, None]
        self.lists, self.table = [], []
        for g in self.gloss:
            same, rest = ([idx[t] for t in dict.fromkeys(self.ideas[g][k])] for k in ("same", "pieces"))
            self.lists.append([(t, k) for ts in (same, rest) for t in ts for k in [ts]])
            self.table.append(np.log(sum(.5 * mean[ts].sum(0) / np.maximum((self.seen[ts] > 0).sum(0), 1)[:, None, None] for ts in (same, rest)) + 1e-9).astype(np.float32))

    def add_affixes(self, size, ends):
        A, at_end = collections.defaultdict(list), np.arange(size)[None, None, :] == ends
        for r, a, f in affixes():
            A[r].append((a, f))
        gains, first = collections.defaultdict(list), np.arange(size)[None, :, None] == 0
        for r, gain in lay(self.W, set(A)):
            for a, f in A[r]:
                self.said.append([("Catawba", ("-" + f if a["side"] == "ending" else f + "-"), a["does"], "grammar list: " + ", ".join(a["grammar"]))])
                gains[a["id"]].append((np.where(at_end if a["side"] == "ending" else first, gain, -BIG), len(self.said) - 1))
        for l, g in enumerate(self.gloss):
            ids = [x for x in ev.read(AFFIXES)["meanings"][g] if x in gains]
            best, which, charge = self.gram.copy(), self.gram_is.copy(), math.log(12 + len(ids))
            for x, k in (y for i in ids for y in gains[i]):
                m = x - charge > best
                best[m], which[m] = (x - charge)[m], k
            self.grams[l], self.grams_is[l] = best, which

    def score(self, l, roots=1):
        """The best total for every word under list l. Openings and endings alone don't count as an explanation."""
        t, n, gram = self.table[l], self.W.n, self.grams.get(l, self.gram)
        no, yes = np.zeros((len(self.names), n)), np.full((len(self.names), n), -BIG)
        for j in range(1, n):
            no[:, j] = np.maximum(no[:, j - 1], np.max([no[:, i] + gram[:, i, j] for i in range(j)], 0))
            yes[:, j] = np.maximum(yes[:, j - 1], np.max([np.maximum(yes[:, i] + np.maximum(gram[:, i, j], t[:, i, j]), no[:, i] + t[:, i, j]) for i in range(j)], 0))
        return np.array([yes[a, len(w)] for a, w in enumerate(self.W.words)])

    def splits(self, a, l=None, keep=1):
        """[(score, [(letters, gain, sources or None)])], best first."""
        l = a if l is None else l
        w, out, T = self.W.words[a], [], self.table[l]
        gram, gram_is = self.grams.get(l, self.gram), self.grams_is.get(l, self.gram_is)
        cand = collections.defaultdict(list)
        for i in range(len(w)):
            for j in range(i + 1, len(w) + 1):
                if T[a, i, j] > -1:
                    t = max(self.lists[l], key=lambda t: self.sum[t[0], a, i, j] / max(self.seen[t[0], a], 1e-6) / len(t[1]))[0]
                    cand[i].append((j, float(T[a, i, j]), self.which[t, a, i, j], self.terms[t]))
                if gram[a, i, j] > -.5:
                    cand[i].append((j, float(gram[a, i, j]), gram_is[a, i, j], None))

        def go(i, got, total, roots):
            if i == len(w):
                if roots:
                    out.append((total, got))
                return
            go(i + 1, got + [(w[i], 0.0, None, None)], total, roots)
            for j, g, s, t in cand[i]:
                go(j, got + [(w[i:j], g, self.said[s], t)], total + g, roots + (t is not None))
        go(0, [], 0.0, 0)
        return sorted(out, key=lambda x: -x[0])[:keep]


def show(split):
    out, loose = [], ""
    for x, g, src, t in split:
        if src is None:
            loose += x
            continue
        if loose:
            out.append(f"{loose}?"); loose = ""
        s = src[0]
        out.append(f"{x} = {s[1]} ‘{s[2][:40]}’ {s[0]} [{s[3]}]{f' and {len(src) - 1} more' if len(src) > 1 else ''} {g:+.1f}")
    return " | ".join(out + ([f"{loose}?"] if loose else []))


def luck(M, rows, rng):
    """For each word in rows: the share of other meanings that explain it at least as well, once words and lists that always score high are allowed for."""
    R = M - M.mean(1, keepdims=True) - M.mean(0, keepdims=True) + M.mean()
    share = np.array([[(np.delete(R[a], l) >= R[a, l]).mean() for l in range(R.shape[1])] for a in rows])
    own = np.array([share[k, a] for k, a in enumerate(rows)])
    runs = np.array([[share[k, l] for k, l in enumerate(rng.permutation(R.shape[1])[:len(rows)])] for _ in range(SHUFFLES)])
    return own, runs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--siouan", action="store_true"); ap.add_argument("--grammar", action="store_true"); ap.add_argument("--word"); ap.add_argument("--json")
    a = ap.parse_args()
    run = Run(a.siouan, a.grammar)
    if a.word:
        k = run.names.index(ev.bare(a.word))
        for s, x in run.splits(k, keep=10):
            print(f"{s:5.1f}  {show(x)}")
        return
    M = np.stack([run.score(l) for l in range(len(run.names))], 1)
    rng, own = np.random.default_rng(1709), {}
    for name, rows in (("Explained by scholars", np.flatnonzero(~run.open)), ("Unexplained", np.flatnonzero(run.open))):
        o, runs = luck(M, rows, rng)
        own.update(zip(rows, o))
        print(f"{name}: {len(rows)} words")
        for cut in (.02, .05, .1, .2):
            n, by = (o <= cut).sum(), (runs <= cut).sum(1)
            print(f"   better than all but {cut:.0%} of other meanings: {n} words; {by.mean():.1f} when the meanings are shuffled; {(by >= n).mean():.1%} of shuffles do as well")
    out = []
    print("\nBest splits, unexplained words")
    for k in sorted(np.flatnonzero(run.open), key=lambda k: own[k]):
        s = run.splits(k, keep=3)
        out.append({"word": run.names[k], "gloss": run.gloss[k], "share": float(own[k]), "splits": [{"score": t, "text": show(x)} for t, x in s]})
        print(f"{own[k]:.2f} {run.names[k]} ‘{run.gloss[k]}’ {s[0][0]:.1f}: {show(s[0][1])}" if s else f"{own[k]:.2f} {run.names[k]} ‘{run.gloss[k]}’: nothing")
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
