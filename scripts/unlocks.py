#!/usr/bin/env python3
"""What could be built once people agree on each word part.

    python scripts/unlocks.py            # check unlocks.json and print the ranking
    python scripts/unlocks.py --write    # and write docs/WHAT_PIECES_UNLOCK.md

A word counts as unlocked by a part only when every other part it needs is agreed too, so the parts are also put in the order that opens words soonest.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from woccon_reconstruction import evidence as ev, word_parts as wp  # noqa: E402

DATA, PAGE = ev.read(ev.LANG / "unlocks.json"), ev.read(ev.LANG / "word_review.json")
PARTS = [i for s in PAGE["sections"] if s["id"] == "parts" for i in s["items"]]
STRONG = set(PAGE["strongest"])
SHEETS = {i["id"]: i for s in PAGE["sections"] if s["id"] == "suggested" for i in s["items"]}
WAITING = [(SHEETS[k], n["pieces"]) for k, n in PAGE["needs"].items() if not n["no_piece"]]      # earlier suggestions that agreement can bring back


def part(name):
    """The part on the Reconstruction page with this meaning; `meaning@form` where two parts share one."""
    means, _, form = name.partition("@")
    got = [p for p in PARTS if p["sub"] == means and (not form or ev.bare(p["title"]) == ev.bare(form))]
    assert len(got) == 1, (name, [p["title"] for p in got])
    return got[0]


def check():
    known = {ev.bare(w[0]) for w in ev.woccon()}
    for w in DATA["words"]:
        need = [part(p) for p in w["parts"]]
        assert not ev.hidden("", w["meaning"]), w["meaning"]
        assert all(ev.bare(r) in known and ev.bare(r) in wp.lawson() for r in w.get("recorded", [])), w
        if w.get("alone"):
            assert need[0]["place"] == "root" and need[0]["words"], w
        else:
            assert w["order"] in ("owner first", "describer after") and w["model"] and w["cite"], w
            source, _, page = w["cite"].partition(":")
            assert source in ("fecher2026",) or any(r[2] == source and str(r[3]).startswith(page) for r in ev.catawba()), w["cite"]
    for p in DATA["phrases"]:
        [part(x) for x in p["parts"]]
    [part(x) for x in DATA["no_new_word"]]
    used = {part(x)["id"] for g in ("words", "phrases") for w in DATA[g] for x in w["parts"]} | {part(x)["id"] for x in DATA["no_new_word"]}
    assert STRONG <= used, STRONG - used


def steps():
    """Parts in the order that opens words soonest: at each step the smallest set that opens the most words for each part to agree on."""
    left = {w["meaning"]: {part(p)["id"] for p in w["parts"]} for w in DATA["words"]}
    left |= {f"{i['sub']} (earlier suggestion)": set(n) for i, n in WAITING}
    done, out = set(), [([], [m for m, n in left.items() if not n])]
    left = {m: n for m, n in left.items() if n}
    while left:
        def gain(s):
            return len([m for m, n in left.items() if n <= done | s])
        best = max((n - done for n in left.values()), key=lambda s: (gain(s) / max(1, len(s)), len(s & STRONG), -len(s), sorted(s)))
        done |= best
        opened = [m for m, n in left.items() if n <= done]
        out.append((sorted(best), opened))
        left = {m: n for m, n in left.items() if m not in opened}
    return out


def _community():
    """Meanings the community has a word for: Rebecca Fecher's list, the community sheet, and its wider meanings for Lawson's words."""
    return [w["english"] for w in ev.read(ev.LANG / "community_words.json")["words"]] + [w[1] for w in ev.woccon()]


def page():
    name = {p["id"]: f"**{p['title']}** ‘{p['sub']}’" for p in PARTS}
    short = {p["id"]: f"*{p['title']}* ‘{p['sub']}’" for p in PARTS}
    has = {m.strip().lower() for g in _community() for m in g.replace("/", ",").split(",")}
    held = lambda w: any(m.strip().lower() in has for m in w["meaning"].split(","))
    mark = lambda w: w["meaning"] + ("†" if held(w) else "")
    row = lambda w: [part(p)["id"] for p in w["parts"]]
    L = ["# What each word part would let us build", "",
         "Made by `scripts/unlocks.py` from `woccon_language/unlocks.json`. Drawn up by Claude on Dec 31, 2026; no linguist has checked it.", "",
         "These are meanings, not Woccon words. Each one still needs its own evidence sheet before anyone sees a spelling. The models show that Catawba speakers or the",
         "community built the meaning this way, not that Woccon speakers did. † means the community already has a word for it, so agreement would back that word or question it.", "",
         "## The 18 strongest parts", "", "| Part | Opens on its own | Opens together with other parts |", "| --- | --- | --- |"]
    for p in sorted((p for p in PARTS if p["id"] in STRONG), key=lambda p: -sum(p["id"] in row(w) for w in DATA["words"])):
        mine = [w for w in DATA["words"] if p["id"] in row(w)]
        alone = [mark(w) for w in mine if len(row(w)) == 1] + [f"phrases: {x['meaning']} (with {x['with']})" for x in DATA["phrases"] if [part(q)["id"] for q in x["parts"]] == [p["id"]]]
        more = [f"{mark(w)} (+ {', '.join(short[q] for q in row(w) if q != p['id'])})" for w in mine if len(row(w)) > 1]
        more += [f"phrases: {x['meaning']} (+ {', '.join(short[part(q)['id']] for q in x['parts'] if part(q)['id'] != p['id'])})" for x in DATA["phrases"] if len(x["parts"]) > 1 and p["id"] in [part(q)["id"] for q in x["parts"]]]
        more += [f"earlier suggestion: {i['sub']}" + (f" (+ {', '.join(short[q] for q in n if q != p['id'])})" if len(n) > 1 else "") for i, n in WAITING if p["id"] in n]
        none = next((v for k, v in DATA["no_new_word"].items() if part(k)["id"] == p["id"]), "")
        L.append(f"| {name[p['id']]} | {'; '.join(alone) or ('Nothing new. ' + none if none else 'nothing by itself')} | {'; '.join(more)} |")
    L += ["", "## Other parts worth settling early", "", "Not among the 18, because they show in only one of Lawson's words or come from the community, but many words need them.", "",
          "| Part | Words that need it |", "| --- | --- |"]
    rest = [(p, [mark(w) for w in DATA["words"] if p["id"] in row(w)] + [f"earlier suggestion: {i['sub']}" for i, n in WAITING if p["id"] in n]) for p in PARTS if p["id"] not in STRONG]
    L += [f"| {name[p['id']]} | {'; '.join(ws)} |" for p, ws in sorted(rest, key=lambda x: -len(x[1])) if ws]
    L += ["", "## The order that opens words soonest", "", "| Agree on | Opens |", "| --- | --- |"]
    L += [f"| {' and '.join(short[p] for p in s) or 'no part, only that a describing word follows its noun'} | {', '.join(ws)} |" for s, ws in steps()]
    L += ["", "## How each compound is modelled", "", "| Meaning | Needs | Recorded words used | Order | Model | Source |", "| --- | --- | --- | --- | --- | --- |"]
    rule = {"owner first": "owner or kind first", "describer after": "describing word after its noun"}
    for w in DATA["words"]:
        if not w.get("alone"):
            L.append(f"| {mark(w)} | {', '.join(short[p] for p in row(w)) or 'no part'} | {', '.join(wp.lawson()[ev.bare(r)][0] for r in w.get('recorded', []))} | {rule[w['order']]} | {w['model']} | {w['cite']} |")
    L += ["", "## How each phrase is modelled", "", "| Phrase | With | Model |", "| --- | --- | --- |"]
    L += [f"| {x['meaning']} (such as {', '.join(x['examples'])}) | {x['with']} | {x['model']} |" for x in DATA["phrases"]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    check()
    if "--write" in sys.argv:
        (ROOT / "docs" / "WHAT_PIECES_UNLOCK.md").write_text(page(), encoding="utf-8")
    print(f"{len(DATA['words'])} meanings, {len(DATA['phrases'])} phrase patterns")
    for s, ws in steps():
        print(len(ws), "|", ", ".join(p.split(":")[-1] for p in s) or "-", "|", ", ".join(ws))
