"""How Lawson spelled Woccon sounds, learned from the words scholars have read, and what his spelling allows for the rest.

    python -m woccon_reconstruction.lawson_spelling            # the key, the word shapes, and how well the key reads a word it hasn't seen
    python -m woccon_reconstruction.lawson_spelling Yenrauhe   # the likeliest readings of one spelling

The pairs are Lawson's spelling beside Rudes's reading (2000, Appendix 1-3). Rudes used Catawba to settle many readings, so the key
carries some of his judgment. Each sound is matched to the letters that could stand for it, and the counts
come from the pairs themselves. Stress is left out. Length and nasal vowels are kept apart from plain ones only in the
counts, because the test shows his spelling seldom tells them apart. Words held back for the test are never used.
"""
from __future__ import annotations

import collections
import functools
import math
import re
import sys
import unicodedata as u

from woccon_reconstruction import evidence as ev

VOWELS = "aeiu"
CONS = "p t k ʔ č s h m n r w y".split()          # rule grammar_5e15ae94
# What letters may stand for a sound at all. A silent e may close a consonant; n or m may follow a nasal vowel.
MAY = {"p": "p+e?|b", "t": "t+e?", "k": "ck?|cc|k+e?|qu?|que?|c", "č": "t?ch|test?|ts?|c", "s": "s+e?|sh|c|x", "h": "h", "m": "m+e?", "n": "n+e?", "r": "r+e?|n+e?",
       "w": "wh?|u|o", "y": "y|i|e|h", "ʔ": "h", "a": "[aeou]|a[uw]h?|ah|ea|oa", "e": "[aei]|e[ear]|au", "i": "[ieyoa]|e[ey]|ie|oo", "u": "[uoae]|oo|o[ua]|aw|augh"}
NASAL = "([aeiou]|au|oo|ou|eu)(n+|m+)e?"
MAY = {k: re.compile(v) for k, v in MAY.items()}
NASAL = re.compile(NASAL)
STRAY, DROPPED = 4.0, 3.5         # cost of a letter that stands for nothing, and of a sound he left out (ʔ and h cost less)
WORD = re.compile(r"[^a-z]")


def letters(s):
    return WORD.sub("", s.lower())


def sounds(form):
    """['w', 'ą', 's', 'e·'] from Rudes's writing, stress and spaces left out."""
    out = []
    for ch in u.normalize("NFD", re.sub(r"\([^)]*\)|[|\-*]", "", form).lower().replace("?", "ʔ")):
        if ch == "\u030c" and out:
            out[-1] = "č" if out[-1] == "c" else out[-1]
        elif ch in "\u0328·" and out:
            out[-1] += ch
        elif ch in VOWELS or ch in CONS or ch == "c":
            out.append(ch)
    return tuple(u.normalize("NFC", s) for s in out)


plain = lambda s: u.normalize("NFD", s)[0] if s != "č" else s


@functools.lru_cache(None)
def pairs():
    """[(Lawson's letters, sounds, meaning)], one per word; phrases Rudes read only in part are left out."""
    ids, out = ev.locked()[0], {}
    for s in ev._sets():
        f, r = s.get("lawson_form_corrected") or s.get("lawson_form"), s.get("woccon_reconstituted")      # a printer's slip isn't how Lawson spelled
        if f and r and s["id"] not in ids and "|" not in r and "(" not in r and r != f and not ev.hidden(f, s["gloss"]) and re.search("[·́ʔ?ąęįų]|^[a-z]{2,4}$", u.normalize("NFC", r)):
            out.setdefault(letters(f), (letters(f), sounds(r), s["gloss"]))
    return list(out.values())


def _may(snd, x):
    return bool(MAY[plain(snd)].fullmatch(x) or "\u0328" in u.normalize("NFD", snd) and NASAL.fullmatch(x))


def _cost(p, s, x):
    if not x:
        return {"ʔ": .2, "h": 1.0}.get(s, DROPPED)
    c = p[s]
    return -math.log((c[x] + .15 / len(x)) / (sum(c.values()) + 2))


def match(word, snd, p):
    """[(sound, letters)] at the lowest cost; a stray letter comes out as ('', letter)."""
    n, m = len(snd), len(word)
    best = {(0, 0): (0.0, None, None)}
    for i in range(n + 1):
        for j in range(m + 1):
            if (i, j) not in best:
                continue
            c = best[i, j][0]
            go = [((i, j + 1), STRAY, ("", word[j]))] if j < m else []
            if i < n:
                go += [((i + 1, j + k), _cost(p, snd[i], word[j:j + k]), (snd[i], word[j:j + k])) for k in range(0, min(5, m - j) + 1) if not k or _may(snd[i], word[j:j + k])]
            for at, d, what in go:
                if c + d < best.get(at, (9e9,))[0]:
                    best[at] = (c + d, (i, j), what)
    out, at = [], (n, m)
    while at != (0, 0):
        _, back, what = best[at]
        out.append(what)
        at = back
    return out[::-1]


def learn(rows, rounds=6):
    """{sound: Counter of letters}; short, long and nasal vowels share what they have in common."""
    p = collections.defaultdict(collections.Counter)
    for _ in range(rounds):
        new = collections.defaultdict(collections.Counter)
        for w, snd, _ in rows:
            for s, x in match(w, snd, p):
                if s and x:
                    for t in {s, plain(s)} | ({plain(s) + "·"} if s in VOWELS else set()):
                        new[t][x] += 1 if t == s else .5
        p = new
    return p


def _after(rows):
    """How often each sound follows each other one (plain values), for ranking readings."""
    c = collections.defaultdict(collections.Counter)
    for _, snd, _ in rows:
        for a, b in zip(("#",) + tuple(map(plain, snd)), tuple(map(plain, snd)) + ("#",)):
            c[a][b] += 1
    return c


def read(word, rows=None, keep=8, beam=60):
    """[(cost, plain sounds)], likeliest first. Silent ʔ and h are left out: his spelling can't show them."""
    rows = rows if rows is not None else pairs()
    p, aft, w = learn(rows), _after(rows), letters(word)
    vocab = [s for s in CONS if s != "ʔ"] + [u.normalize("NFC", v + t) for v in VOWELS for t in ("", "\u0328")]
    step = lambda a, b: -math.log((aft[a][b] + .5) / (sum(aft[a].values()) + .5 * (len(vocab) + 1)))
    at = collections.defaultdict(dict)
    at[0]["#",] = 0.0
    for j in range(len(w)):
        for path, c in sorted(at[j].items(), key=lambda x: x[1])[:beam]:
            for s in vocab:
                for k in range(1, min(5, len(w) - j) + 1):
                    x = w[j:j + k]
                    if not _may(s, x):
                        continue
                    t, q = c + _cost(p, s, x) + step(plain(path[-1]), plain(s)), path + (s,)
                    if t < at[j + k].get(q, 9e9):
                        at[j + k][q] = t
    done = {}
    for q, c in at[len(w)].items():                 # n written after a vowel may be the vowel's own nasal sound: both are kept
        done["".join(q[1:])] = c + step(plain(q[-1]), "#")
    return sorted((c, x) for x, c in done.items())[:keep]


def _edits(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (x != y))
    return d[-1]


def heard(snd):
    return "".join(plain(s) for s in snd if s != "ʔ")


def _one(i):
    rows = pairs()
    w, snd, g = rows[i]
    got = read(w, rows[:i] + rows[i + 1:], keep=5)
    want, got = heard(snd), [heard(sounds(x)) for _, x in got]
    return w, g, want, got, _edits(want, got[0] if got else "")


def test():
    """Each word read from a key learned without it: [(spelling, meaning, Rudes's sounds, first five readings, sounds wrong in the first)]."""
    from multiprocessing import Pool
    with Pool() as pool:
        return pool.map(_one, range(len(pairs())), 2)


def key():
    """{sound: Counter of (letters, place)} and the examples, long and nasal vowels kept apart."""
    p, count, ex = learn(pairs()), collections.defaultdict(collections.Counter), collections.defaultdict(list)
    for w, snd, g in pairs():
        for s, x in match(w, snd, p):
            count[s or "stray"][x] += 1
            ex[s or "stray", x].append(w)
    return count, ex


def shapes():
    """Which consonants start and end words, and which stand side by side."""
    first, last, side, hiatus = (collections.defaultdict(list) for _ in range(4))
    for w, snd, _ in pairs():
        s = [plain(x) for x in snd]
        first[s[0]].append(w)
        last[s[-1]].append(w)
        for a, b in zip(s, s[1:]):
            if a not in VOWELS and b not in VOWELS:
                side[a + b].append(w)
            if a in VOWELS and b in VOWELS:
                hiatus[a + b].append(w)
    return first, last, side, hiatus


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for w in sys.argv[1:]:
            print(w, "  ".join(f"{x} ({c:.1f})" for c, x in read(w)))
        raise SystemExit
    count, ex = key()
    print(len(pairs()), "words\n")
    for s in sorted(count, key=lambda s: (s == "stray", plain(s) in VOWELS, plain(s), s)):
        print(s, sum(count[s].values()), " ".join(f"{x or '(nothing)'}:{n}" + (f"[{ex[s or "stray", x][0]}]" if n < 3 else "") for x, n in count[s].most_common()))
    for name, d in zip(("starts", "ends", "side by side", "vowels side by side"), shapes()):
        print(name, " ".join(f"{k}:{len(v)}" + (f"[{v[0]}]" if len(v) < 3 else "") for k, v in sorted(d.items(), key=lambda x: -len(x[1]))))
    T = test()
    print("\nread unseen:", sum(t[4] == 0 for t in T), "of", len(T), "exact; in first five:", sum(t[2] in t[3] for t in T),
          "; sounds wrong:", sum(t[4] for t in T), "of", sum(len(t[2]) for t in T))
    for t in T:
        print("  ", *t)
