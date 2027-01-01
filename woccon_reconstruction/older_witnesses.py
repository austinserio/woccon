"""Find who can speak for the older sounds of a Catawba word: the first people to write Catawba down, and the older forms linguists have published.
What each may be trusted on is measured against Siebert's careful records, not assumed (older_witnesses.json, "rules")."""
from __future__ import annotations

import collections
import functools
import re
import unicodedata as u

from woccon_reconstruction import evidence as ev, piece_matches as pm

DATA = ev.read(ev.LANG / "older_witnesses.json")
CAREFUL = ("siebert_cards", "siebert_ling_notes", "siebert1945a", "siebert1945b")
HOOK = "\u0328"


def spell(form):
    """An early spelling as sounds. n, ng, a raised n, or m before p or b, closing a syllable after a vowel, is a nasal mark on that vowel."""
    f = re.sub("[-‑]", "|", u.normalize("NFD", form.lower()))                # a hyphen parts two syllables, so vowels on either side stay two
    f = re.sub(r"tch|tc|ch", "č", re.sub("[^a-zⁿñ|\u0328 ]", "", f.replace("n\u0303", "ñ"))).replace("sh", "š").replace(" ", "")
    f = re.sub(r"([^aeiou])\|+|\|+(?=[^aeiou])", r"\1", f)
    f = re.sub(r"(?<=[aeiou])h?(ng|ⁿ|ñ|n(?![aeiouyn])|m(?=[pb]))", HOOK, f)
    f = re.sub(r"([^\u0328])\1+", r"\1", f)
    out = []
    for c in f:
        if c == "|":
            out.append(c)
        elif c == HOOK:
            if out and not out[-1].endswith(HOOK):
                out[-1] += c
        elif c in "aeiou" and out and out[-1] in list("aeiou"):
            continue                                                  # ee, oo, au, ay: one vowel, and only its first letter is kept
        elif not c.isspace() and c not in "ⁿñ":
            out.append(c)
    return tuple(u.normalize("NFC", x) for x in out if x != "|")


def writer(r):
    src = r["cite"].split(":")[0]
    for w in DATA["writers"]:
        if src in w["sources"] or src == "taukchiray_dict" and re.search(w["named"], r["who"] or ""):
            return w["id"]
    return None


@functools.lru_cache(None)
def early():
    """[(writer, form, gloss, cite)], held-back words left out."""
    return tuple((w, r["form"], r["gloss"], r["cite"]) for r in pm.records() if (w := writer(r)) and not ev.hidden(r["form"], r["gloss"]))


def _means(gloss):
    """Every meaning in an entry, as sets of words: the whole of it, and each part between commas or semicolons."""
    return {frozenset(ev.terms(x)) for x in [gloss, *re.split(r"[;,(]", gloss)]} - {frozenset()}


def records(form, means, limit=.45):
    """{writer: [(form, cite)]} for early records with one of these meanings that sound like the Catawba form."""
    want, out = {frozenset(ev.terms(m)) for m in means} - {frozenset()}, collections.defaultdict(list)
    for w, f, g, cite in early():
        if want & _means(g) and min(ev.unlike(form, f), ev.unlike(f, form, True) if len(ev._segs(form)) > 3 else 1) < limit:
            if f not in [x for x, _ in out[w]]:
                out[w].append((f, cite))
    return dict(out)


@functools.lru_cache(None)
def published():
    """[(who, form, meaning, Catawba forms, leans on Woccon?)] from the Comparative Siouan Dictionary. Proto-Siouan is Catawban's sister, not its parent."""
    out = []
    for e in ev.read(ev.LANG / "csd_catawban.json")["entries"]:
        for level, name in (("proto_catawban", "Proto-Catawban"), ("proto_siouan_catawban", "Proto-Siouan-Catawban"), ("proto_siouan", "Proto-Siouan")):
            for f in re.split("[,~]", re.sub(r"\[.*?\]|\(\?\)|\{.*?\}", "", (e.get(level) or [""])[0])):
                if f.strip() and not f.strip().startswith(("-", "*-")):          # a form with a hyphen in front is only an ending
                    out.append((f"{name} {f.strip()} (csd2015:entry {e['id']})", f.strip(), e["gloss"], tuple(e.get("catawba") or []), level != "proto_siouan" and bool(e.get("woccon"))))
    return tuple(out)


def older_forms(form, means, test=True):
    """Published older forms for the same word: same meaning, and set beside a Catawba form like this one. In a test, none that lean on the Woccon word."""
    want = set().union(*(ev.terms(m) for m in means))
    return [(who, f) for who, f, g, cat, leans in published() if want & set(ev.terms(g)) and not (test and leans)
            and any(ev.unlike(form, re.sub(r"\[.*?\]|\{.*?\}|[-ʔ]", "", c)) < .4 for c in cat)]


@functools.lru_cache(None)
def reliability(skip=frozenset()):
    """{writer: (nasal vowels marked, nasal vowels, plain vowels marked, plain vowels)} against Siebert's record of the same word.
    skip: meanings under test, left out so that no word vouches for itself. A vowel beside m or n is left out, since nobody can say whose n it is."""
    from learn_sound_changes import VOWELS, align, base, sounds
    careful, out, seen = collections.defaultdict(list), {}, set()
    for r in pm.records():
        if r["cite"].startswith(CAREFUL) and not ev.hidden(r["form"], r["gloss"]):
            careful[frozenset(ev.terms(r["gloss"]))].append(r["form"])
    for w, f, g, _ in early():
        t = frozenset(ev.terms(g))
        if not t or t & skip or t not in careful:
            continue
        best = min(careful[t], key=lambda c: ev.unlike(c, f))
        if ev.unlike(best, f) > .35 or (w, f, best) in seen:
            continue
        seen.add((w, f, best))
        a, b = sounds(best.split()[0]), spell(f.split()[0])
        n = out.setdefault(w, [0, 0, 0, 0])
        for x, y, i in align(a, b):
            if x and y and base(x) in VOWELS and base(y) in VOWELS and not any(z in ("m", "n") for z in a[max(0, i):i + 2]):
                k = 0 if HOOK in u.normalize("NFD", x) else 2
                n[k + 1] += 1
                n[k] += HOOK in u.normalize("NFD", y)
    return {w: tuple(n) for w, n in out.items()}


def trusted(w, marked, skip=frozenset()):
    """May this writer's marked (or unmarked) vowel count?"""
    a, n, b, p = reliability(skip).get(w, (0, 0, 0, 0))
    return p >= 20 and b / p <= .05 if marked else n >= 10 and a / n >= .9
