#!/usr/bin/env python3
"""Which waiting Catawba words are worth a person's time first, for Woccon.

    python scripts/review_first.py --pending rows.json     # rows: catawba, english, short_title, source_page (the live waiting words)

Writes woccon_language/catawba_review_first.json, which the review screens follow, and docs/CATAWBA_REVIEW_FIRST.md. A word is listed when its meaning is
that of a word part, of a word those parts could build, or of one of Lawson's unexplained words, and no confirmed Catawba word with that meaning already looks
like it: one more spelling of a word we have confirmed elsewhere tells us nothing new. After those come names of things we have from this one place only.
"""
import argparse
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from woccon_reconstruction import evidence as ev, word_parts as wp  # noqa: E402

OUT = ev.LANG / "catawba_review_first.json"
ALIKE = .75        # share of letters two spellings have in common, marks left out, to count as the same word
GROUPS = {
    "strongest": ("Means the same as one of the 18 strongest word parts", "skin, tree, wood, corn, grass, weed, snake, sky, dress, skirt, pot, two, three, seven, eight"),
    "needed": ("Means the same as another word part, or as a word the parts could build",
               "little, small, big, stone, rock, river, creek, person, people, string, cord, foot, powder, dust, flour, hot, blue, green, arrow, arrowhead, point, sharp, bake, "
               "old woman, grandmother, woman, man, boy, girl, root, swamp, thunder, ribbon, pebble, corncob, cornbread, wheat, rattlesnake, milky way, bark, puppy, child, belly, oak, "
               "give, eat, uncle"),
    "unexplained": ("Means the same as one of Lawson's unexplained words", None),
    "only_here": ("The name of a thing, and the only record of it we have",
                  "mule, rooster, quilt, cockleburs, cousin, jaybird, loggerhead, muskmelon, thief, wood bark, bow string, broom straw, chinkaberries, turtle dove, tame goose, "
                  "billy goat, leatherwinged bat, mud dauber, cave, night owl, winter time, garden seed, mother's sister, father's sister, step-father, great grandmother, pocket knife, "
                  "rocking chair, smoothing iron, black pepper, red dirt, house rat, thicket, north, south, breast bone, cat tail, swift current, comet, heaven, awl"),
}


def meanings():
    out = {}
    for k, (_, text) in GROUPS.items():
        for m in text.split(", ") if text else [x for f, g in wp.unexplained() if ev.bare(f) != "yuppame" for x in re.split(r"[,;/]| or ", g)]:
            if ev.terms(m):
                out.setdefault(tuple(ev.terms(m)), k)
    return out


def ranked(rows):
    want, sure, out = meanings(), [r for r in ev.catawba() if r[4]], []
    order = list(GROUPS)
    for r in rows:
        form, gloss = r["catawba"], r["english"]
        if ev.hidden(form, gloss) or set(re.findall(r"\w+", form.lower())) <= set(re.findall(r"\w+", gloss.lower())):      # held back, or English taken for Catawba
            continue
        plain = re.sub(r"\[.*?\]|\(.*?\)", "", gloss)
        got = [(order.index(k), t) for t, k in want.items() if ev._near(plain, list(t)) == 2]
        if not got:
            continue
        g, t = min(got)
        same = [c[0] for c in sure if ev._near(c[1], list(t)) == 2]
        if any(difflib.SequenceMatcher(None, ev.bare(c), ev.bare(form)).ratio() >= ALIKE for c in same) or (order[g] == "only_here" and same):
            continue
        out.append((g, len(same), " ".join(t), {"catawba": form, "english": gloss, "source": r.get("short_title") or r.get("title"), "page": r.get("source_page"),
                                                "group": order[g], "confirmed": len(same)}))
    return [x[3] for x in sorted(out, key=lambda x: (*x[:3], x[3]["catawba"]))]


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--pending", required=True, type=Path)
    rows = json.loads(a.parse_args().pending.read_text(encoding="utf-8"))
    words = ranked(rows)
    OUT.write_text(json.dumps({"about": "Waiting Catawba words to look at first, in order; the review screens follow it. Made by scripts/review_first.py. It gives an order only: "
                                        "nothing here is confirmed.", "groups": {k: v[0] for k, v in GROUPS.items()}, "words": words}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    L = ["# Catawba words to review first", "", f"Made by `scripts/review_first.py`. {len(words)} of {len(rows):,} waiting words. None of them is confirmed yet.", "",
         "The rest repeat a word we have already confirmed, or have a meaning that doesn't touch Woccon's word parts or Lawson's unexplained words."]
    for k, (title, _) in GROUPS.items():
        mine = [w for w in words if w["group"] == k]
        L += ["", f"## {title} ({len(mine)})", "", "| Catawba, as read so far | Meaning | Source | Confirmed words with this meaning |", "| --- | --- | --- | --- |"]
        L += [f"| {w['catawba']} | {w['english']} | {w['source']}{', p. ' + str(w['page']) if w['page'] else ''} | {w['confirmed']} |".replace("\n", " ") for w in mine]
    (ROOT / "docs" / "CATAWBA_REVIEW_FIRST.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(len(words), {k: sum(w["group"] == k for w in words) for k in GROUPS})
