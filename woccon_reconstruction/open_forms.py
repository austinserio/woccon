"""Regenerate a Woccon stem from a Catawba one, keeping settled and open sounds apart.

    slots = regenerate("yúhiyą?", esaw="nų́?mą?")      # one Slot per sound
    show(slots)                                        # "{y/r}úhiy{a·/ą}?"   for reviewers
    working(slots)                                     # "yúhiya·?" + the open sounds, for everyone else

There are no language rules in this file. They come from the approved rule database through rule_base.py, and
woccon_language/rule_use.json says what each one does to a sound. Change or remove a rule there and the words change.
The first option for an open sound is only the likelier one: `working` uses it, and always lists what it left out.
Endings and prefixes are grammar and are NOT rebuilt here (they differ in about a third of the known pairs);
word_case.py asks about them. Output is a proposal for people to judge.
"""
from __future__ import annotations

import re
import unicodedata as u
from dataclasses import dataclass

from woccon_reconstruction.rule_base import readings, rules

VOWELS = set("aeiou")
HOOK, ACUTE = "\u0328", "\u0301"


@dataclass
class Slot:
    options: list          # Woccon sounds, likelier first; one option = settled
    why: str = ""
    warn: str = ""         # something may be missing before this sound
    cite: tuple = ()       # "source:page" for `why`, keys as in woccon_language/older_forms.json
    warn_cite: tuple = ()
    heard: tuple = ()      # the Catawba sound this answers to: (letter, nasal, long, first in its word)
    rules: tuple = ()      # ids of the database rules behind it
    outside: tuple = ()    # said when a step rests on something that isn't in the database yet

    @property
    def settled(self):
        return len(self.options) == 1


def split(form):
    """'į́ti' -> [('i', nasal, long, accent), ...]; consonants carry False marks."""
    out = []
    for ch in u.normalize("NFD", form.lower().replace("ʔ", "?").replace("•", "·")):
        if ch == HOOK and out:
            out[-1][1] = True
        elif ch in "·:" and out:
            out[-1][2] = True
        elif ch == ACUTE and out:
            out[-1][3] = True
        elif ch == "\u030c" and out:
            out[-1][0] = {"s": "š", "c": "č"}.get(out[-1][0], out[-1][0])
        elif ch.isalpha() or ch in "? ":
            out.append([ch, False, False, False])
    return [tuple(x) for x in out]


def _v(base, nasal=False, long=False, accent=False):
    return u.normalize("NFC", base + (HOOK if nasal else "") + (ACUTE if accent else "")) + ("·" if long else "")


def _initial(form):
    s = split(form.lstrip("*")) if form else []
    return s[0][0] if s else ""


def _options(b, nasal, long, acc, gives, reading):
    """The Woccon sounds one reading offers for one Catawba sound."""
    out = []
    for g in gives:
        if g == "database":           # straight from the sound rules: Woccon side of each rule whose Catawba side is this sound
            out += [rules()[r].woccon for r in reading["rules"] if b in rules()[r].catawba.split("|") and rules()[r].woccon]
        elif g in ("same", "long", "nasal"):
            out.append(_v(b, nasal=g == "nasal", long=g == "long" or (g == "same" and long), accent=acc) if b in VOWELS else b)
        elif g == "a·":
            out.append(_v("a", long=True, accent=acc))
        else:
            out.append(g)
    return out


def _names(b, nasal, long):
    """What a reading may call this sound."""
    if b not in VOWELS:
        return {b, "C"}
    return {"V̨", b + HOOK} if nasal else {"V·"} if long else {"V"}


def _bears(reading, at):
    if not at["names"] & set(u.normalize("NFD", reading["sound"]).split()):
        return False
    when = reading.get("when", {})
    return all(re.search(v, at["word"]) is not None if k == "word" else v in at[k] for k, v in when.items())


def regenerate(catawba, *, esaw=None, siouan_initial=None, siouan_nasal=None):
    """esaw: the Esaw form when `catawba` is Saraw. siouan_initial: 'y' or 'r' in the Siouan match.
    siouan_nasal: {position: True/False}, whether the Siouan match has a nasal vowel there.

    A sound that no rule in the database covers comes back with no reason, and word_case.py refuses it."""
    S, out, known = split(catawba), [], readings()
    for i, (b, nasal, long, acc) in enumerate(S):
        start = i == 0 or S[i - 1][0] == " "
        if b == " ":
            out.append(Slot([" "]))
            continue
        first = max((k for k in range(i + 1) if S[k][0] == " "), default=-1) + 1
        last = next((k for k in range(i, len(S)) if S[k][0] == " "), len(S))
        word = S[first:last]
        at = {"names": {u.normalize("NFD", x) for x in _names("ʔ" if b == "?" else b, nasal, long)}, "at": {"start" if start else "inside"},
              "near": {"nasal"} if any(x[1] for x in word) else set(),
              "after": {"consonant"} if not start and S[i - 1][0] not in VOWELS | {"?"} and b not in VOWELS | {"?"} else set(),
              "siouan": ({siouan_initial} if start else set()) | ({"nasal"} if (siouan_nasal or {}).get(i) else set()),
              "word": "".join(_v(x[0], long=x[2]) if x[0] in VOWELS else x[0] for x in word)}
        opts, whys, cites, by, warn, warn_cite, notes = [], [], [], [], "", (), []
        for r in known:
            if not _bears(r, at):
                continue
            if "missing" in r:
                text, cite = next(v for k, v in r["missing"].items() if b in k or not k)
                warn, warn_cite = text + "; look for it in the oldest Catawba records", (cite,)
                by += r["rules"]
                continue
            got = ["?" if g == "ʔ" else g for g in _options("ʔ" if b == "?" else b, nasal, long, acc, r["gives"], r)]
            if not got:
                continue
            put = r.get("put", "last")
            if put == "only":
                opts, whys, cites, by, notes = got, [], [], [], []
            elif put == "first":
                opts = got + opts
            else:
                opts = opts + got
            whys.append(r["why"])
            cites += r["cite"]
            # a reading for several consonants lists all their rules; keep those about this one
            by += [x for x in r["rules"] if b in VOWELS or not rules()[x].catawba or b in rules()[x].catawba.split("|")]
            notes += [r[k] for k in ("outside",) if k in r]
        opts = list(dict.fromkeys(opts))
        if b == "y" and start and _initial(esaw) == "n" and len(opts) > 1:
            # Bead has Esaw n and Woccon r, but 'man' has Esaw n (husband) and Woccon y (Yauh-he).
            whys.append("Esaw n- does not settle it (Rudes 2003:220, 244)")
            cites += ["rudes2003:220", "rudes2003:244"]
        out.append(Slot(opts or [_v(b, nasal, long, acc) if b in VOWELS else b], "; ".join(w for w in whys if w), warn,
                        tuple(dict.fromkeys(cites)), warn_cite, (b, nasal, long, start), tuple(dict.fromkeys(by)), tuple(notes)))
    return out


def show(slots):
    return "".join(("(V?)" if s.warn else "") + (s.options[0] if s.settled else "{" + "/".join(s.options) + "}") for s in slots)


def working(slots):
    """(one spelling, open sounds): the likelier option everywhere, and each sound that is not settled."""
    notes = [(s.options[0], s.options[1:], s.why) for s in slots if not s.settled]
    notes += [("?", ["a vowel before " + s.options[0]], s.warn) for s in slots if s.warn]
    return "".join(s.options[0] for s in slots), notes
