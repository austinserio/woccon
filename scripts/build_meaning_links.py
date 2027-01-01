#!/usr/bin/env python3
"""Make woccon_language/english_links.json: which English words are tied in meaning, from WordNet, for the evidence lookup.

    npm pack wordnet-db@3.1.14 && tar xzf wordnet-db-3.1.14.tgz
    python scripts/build_meaning_links.py package/dict

Two ties are kept: synonyms, in senses WordNet's own counts show in use (without that, 'mountain' leads to 'pot'), and words whose definitions use each other (mortar, pestle). A tie where only one
definition uses the other was tried on Dec 29, 2026 and left out: about 65 extra Catawba words on every page.
WordNet knows nothing of Woccon or Catawba, so no tie was chosen for an answer. Only ties to a word some Catawba record is glossed with are kept.
"""
import collections
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from woccon_reconstruction import evidence as ev  # noqa: E402


def links(folder):
    glossed = {w for r in ev.catawba() for w in ev.terms(r[1])}
    known = glossed | {w for g, _ in ev.siouan().values() for w in ev.terms(g)} | {w for r in ev.woccon() for w in ev.terms(r[1])}
    same, uses = collections.defaultdict(set), collections.defaultdict(set)
    used = set()                                  # (kind of word, place in the file, word) for senses met at least once in WordNet's texts
    for line in open(Path(folder) / "index.sense", encoding="utf-8"):
        key, place, _, count = line.split()
        if int(count):
            used.add(({"1": "noun", "2": "verb", "3": "adj", "4": "adv", "5": "adj"}[key.split("%")[1][0]], place, key.split("%")[0]))
    for pos in ("noun", "verb", "adj", "adv"):
        for line in open(Path(folder) / f"data.{pos}", encoding="utf-8"):
            if line[0] == " ":
                continue
            head, _, gloss = line.partition(" | ")
            h = head.split()
            raw = {h[4 + 2 * i].split("(")[0].lower() for i in range(int(h[3], 16))}
            words = {ev._stem(w) for w in raw} & known
            for a, b in itertools.permutations({ev._stem(w) for w in raw if (pos, h[0], w) in used} & known, 2):
                same[a].add(b)
            for w in words:
                uses[w] |= set(ev.terms(gloss.split('"')[0])) & known - {w}
    out = {}
    for a in sorted(known):
        s = same[a] & glossed
        m = {b for b in uses[a] if a in uses[b]} & glossed - s
        if s or m:
            out[a] = {k: sorted(v) for k, v in (("same", s), ("each_defines_other", m)) if v}
    return out


if __name__ == "__main__":
    got = links(sys.argv[1])
    legal = [x[4:].strip() for x in itertools.takewhile(lambda x: x[0] == " ", open(Path(sys.argv[1]) / "data.noun", encoding="utf-8"))]
    head = {"about": "English words tied in meaning, from WordNet, made by scripts/build_meaning_links.py. A tie is a place to look, never evidence. Nothing here is a claim about Woccon.", "notice": " ".join(x for x in legal if x)}
    rows = ",\n".join(f"  {json.dumps(a)}: {json.dumps(v)}" for a, v in got.items())
    (ROOT / "woccon_language/english_links.json").write_text(json.dumps(head, indent=1)[:-2] + ',\n "words": {\n' + rows + "\n }\n}\n", encoding="utf-8")
    print(len(got), "words", sum(len(x) for v in got.values() for x in v.values()), "ties")
