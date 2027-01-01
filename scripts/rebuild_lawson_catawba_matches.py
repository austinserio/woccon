#!/usr/bin/env python3
"""Every Lawson 1709 word beside every Catawba word with the same meaning, from all sources.

    python scripts/rebuild_lawson_catawba_matches.py            # writes data/lawson_catawba_matches.json

Unlike link_catawba_lexicon.py, this keeps all the Catawba words (not one "best"), says whether each
spelling was checked against the page, and measures "looks alike" against chance: how often a random
set of Catawba words of the same size would look at least as close to the Lawson word. It only lists
evidence; it never edits the cognate seed. The locked test words are counted, never shown.
"""
from __future__ import annotations

import collections
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from link_catawba_lexicon import STAGING_DIR  # noqa: E402
from woccon_reconstruction.english_woccon import norm_gloss  # noqa: E402

OUT = ROOT / "data/lawson_catawba_matches.json"
SMALL = set("the a an to his her my your our their its he she it is are be i you we they".split())
# Sounds that the different spellers write in different ways, as one letter each. H and vowels are left out.
CLASSES = [(r"tch|tsh|dsh|tc|ts|sch|sh|ch|c(?=[eiy])|z|s|j|š|č", "S"), (r"ck|qu|[kgqcχx]", "K"), (r"[pbfv]", "P"), (r"[td]", "T"),
           (r"[nŋ]", "N"), (r"m", "M"), (r"[rl]", "R"), (r"w", "W"), (r"y", "Y")]


def meanings(s):
    """The separate meanings a gloss lists ("black, blue" is two), without small words or plural endings."""
    out = set()
    for part in re.split(r"[,;/]|\bor\b", re.sub(r"\([^)]*\)|\[[^]]*\]", " ", (s or "").lower())):
        w = [x for x in re.findall(r"[a-z]+", norm_gloss(part) or "") if x not in SMALL]
        w = [re.sub(r"(?<=[^s])s$", "", x) if len(x) > 3 else x for x in w]
        out.add(" ".join(w))
    return out - {""}


def skeleton(form):
    t = unicodedata.normalize("NFD", (form or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    out, i = [], 0
    while i < len(t):
        for pat, cls in CLASSES:
            m = re.compile(pat).match(t, i)
            if m:
                if not out or out[-1] != cls:
                    out.append(cls)
                i = m.end()
                break
        else:
            i += 1
    return "".join(out)


def alike(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0


def main():
    lawson = json.loads((ROOT / "woccon_language/dictionary.json").read_text())["lexicon"]
    seed = json.loads((ROOT / "woccon_language/cognate_sets/rudes_carter_seed.json").read_text())["sets"]
    split = json.loads((ROOT / "data/lawson_holdout_split.json").read_text())
    locked, train = set(split["test_ids"]), set(split["train_ids"])
    fold = lambda s: re.sub(r"[^a-z]", "", unicodedata.normalize("NFD", (s or "").lower()))
    by_form, by_mean = {fold(s["lawson_form"]): s for s in seed}, collections.defaultdict(list)
    for s in seed:
        for g in meanings(s["gloss"]) | meanings(s["lawson_gloss"]):
            by_mean[g].append(s)

    pool = []
    for p in sorted(STAGING_DIR.glob("*.json")):
        src = re.sub(r"^(Catawba Language_)+|\.pdf$", "", p.stem)
        for e in json.loads(p.read_text()).get("catawba_entries") or []:
            m, sk = meanings(e.get("english")), skeleton(e.get("catawba"))
            if m and sk:
                pool.append({"form": e["catawba"], "english": e["english"], "source": src, "sk": sk, "m": m,
                             "checked": (e.get("verification") or {}).get("status") == "verified"})
    same = collections.defaultdict(list)
    for r in pool:
        for g in r["m"]:
            same[g].append(r)
    kinds = collections.Counter(r["sk"] for r in pool)  # each sound pattern counts once

    rows, hidden, counts, known = [], 0, collections.Counter(), collections.Counter()
    for w in lawson:
        m, sk = meanings(w["english"]), skeleton(w["woccon"])
        hit = by_form.get(fold(w["woccon"])) or next((s for g in sorted(m) for s in by_mean.get(g, []) if alike(sk, skeleton(s["lawson_form"])) >= .6), None)
        if hit and hit["id"] in locked:
            hidden += 1
            continue
        cands = list({id(c): c for g in sorted(m) for c in same.get(g, [])}.values())
        sims = {k: alike(sk, k) for k in kinds}
        best = max((sims[c["sk"]] for c in cands), default=0)
        n = len({c["sk"] for c in cands})
        q = sum(v >= best for v in sims.values()) / len(sims) if cands else 1
        chance = 1 - (1 - q) ** n if cands else None
        scholar = (hit or {}).get("catawba_form")
        looks = chance is not None and chance < .05
        group = ("scholar match, found again in our sources" if any(alike(skeleton(scholar), c["sk"]) >= .75 for c in cands)
                 else "scholar match, not found again") if scholar else \
            "new: looks alike" if looks else "same meaning, doesn't look alike" if cands else "no Catawba word with this meaning"
        counts[group] += 1
        if hit and hit["id"] in train and cands:
            known["known pairs with candidates"] += 1
            known["of those, look alike"] += looks
        rows.append({"lawson": w["woccon"], "english": w["english"], "group": group, "seed_id": (hit or {}).get("id"), "scholar_catawba": scholar,
                     "chance": None if chance is None else round(chance, 4), "candidates": sorted(
                         ({"form": c["form"], "english": c["english"], "source": c["source"], "checked": c["checked"], "alike": round(sims[c["sk"]], 2)} for c in cands),
                         key=lambda c: (-c["alike"], not c["checked"]))})
    tested = sum(r["chance"] is not None and not r["scholar_catawba"] for r in rows)
    summary = {"lawson_words": len(lawson), "locked_test_words_hidden": hidden, "groups": dict(counts), "known_pairs": dict(known),
               "new_tested": tested, "new_alike_expected_by_luck": round(tested * .05, 1)}
    OUT.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    for r in rows:
        if r["group"].startswith("new"):
            print(f"  {r['lawson']:16} {r['english']:22} {r['chance']:<7}", "; ".join(f"{c['form']}{'' if c['checked'] else '?'} [{c['source'][:8]}]" for c in r["candidates"][:3]))


if __name__ == "__main__":
    main()
