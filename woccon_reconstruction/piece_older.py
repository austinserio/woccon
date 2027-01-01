"""Older forms for a Woccon piece: those scholars have published (woccon_language/piece_older_forms.json), and our own drafts (piece_older_drafts.json).

    python -m woccon_reconstruction.piece_older     # stop if a form isn't in the source it names

Published proposals only. A form has to stand in the record we hold of its source (csd_catawban.json or older_forms.json), so one that
nobody proposed can't be shown. Proto-Siouan is a sister of Proto-Catawban, not Woccon's ancestor, and is labelled that way.
Our drafts are kept apart from those. Each names the records it rests on, and how sure it can be follows from which kinds of record it has.
"""
import json
import unicodedata

from woccon_reconstruction import evidence as ev, older_witnesses as ow, part_inventory as pi, piece_matches as pm, word_case as wc

FILE = ev.LANG / "piece_older_forms.json"
DRAFTS = ev.LANG / "piece_older_drafts.json"
SURE = {
    "outside": "Lawson, Catawba and a Siouan relative all support it",
    "both": "Lawson and Catawba support it, but nothing outside them settles it",
    "weak": "Thin: only one of Lawson’s words shows it",
    "none": "No form can be drafted yet",
}
LEVELS = {     # nearest to Woccon first
    "proto_catawban": "Proto-Catawban, the parent of Woccon and Catawba",
    "proto_siouan_catawban": "Proto-Siouan-Catawban, the parent of the whole family",
    "proto_siouan": "Proto-Siouan, the sister branch, for comparison",
}
same = lambda s: unicodedata.normalize("NFC", s).replace("•", "·").strip()


def load():
    return {(p["piece"], p["means"]): p for p in ev.read(FILE)["pieces"]}


def _published(form):
    """Is this form, at this level, in the source it cites?"""
    src, _, where = form["cite"].partition(":")
    if src == "csd2015":
        entry = next((e for e in ev.read(ev.LANG / "csd_catawban.json")["entries"] if f"entry {e['id']}" == where), {})
        return same(form["form"]) in map(same, entry.get(form["level"], []))
    return any(same(x["form"].split(' "')[0]) == same(form["form"]) and x["by"] == form["by"] and form["cite"] in w["sources"]
               for w in ev.read(ev.LANG / "older_forms.json")["words"] for x in w.get(form["level"], []))


def problems():
    out, have = [], {(p["piece"], p["means"]) for p in pi.parts()}
    known = ev.read(ev.LANG / "older_forms.json")["sources"]
    if len(load()) != len(ev.read(FILE)["pieces"]):
        out.append("a piece is listed twice")
    for key, p in load().items():
        name = f"{key[0]} ‘{key[1]}’"
        if key not in have:
            out.append(f"{name}: not a piece in the inventory")
        if ev.hidden("", key[1]) or ev.hidden("", json.dumps(p["says"])):
            out.append(f"{name}: held back for the test")
        if not (p["forms"] and p["says"].strip() and p["open"] and p["cite"]):
            out.append(f"{name}: needs a form, what it rests on, what is open and a source")
        out += [f"{name}: {c} is not a source we know" for c in p["cite"] if c.split(":")[0] not in known]
        out += [f"{name}: {f['form']} is not at {f['cite']} as {f['level']}" for f in p["forms"] if f["level"] not in LEVELS or not _published(f)]
    return out


def drafts():
    return {(p["piece"], p["means"]): p for p in ev.read(DRAFTS)["pieces"]}


def _recorded(r, words):
    """Is this record where the draft says it is?"""
    if r["side"] == "woccon":
        return bool(words.get(r["form"]))                             # Lawson's own letters show the piece, not only Rudes's reading
    if r["side"] == "catawba":
        return bool(pm.record(r))
    if r["side"] == "early":
        return any(f == r["form"] and w == r["by"] and c.replace(":?", ":list") == r["cite"] for w, f, _, c in ow.early())
    src, _, where = r["cite"].partition(":entry ")
    if src == "csd2015":
        entry = next((e for e in ev.read(ev.LANG / "csd_catawban.json")["entries"] if str(e["id"]) == where), {})
        return any(same(r["form"]) in same(x) for l in ("proto_siouan", "proto_siouan_catawban") for x in entry.get(l) or [])
    return any(r["cite"] == x["cite"] and r["form"] in x["text"] for x in ev.read(ev.LANG / "catawba_grammar/gathered.json")["statements"])


def draft_problems():
    """Every piece Lawson shows twice has a draft or a reason for none, every record is real, and nothing claims to be surer than its records allow."""
    out, parts = [], {(p["piece"], p["means"]): p for p in pi.parts()}
    if set(drafts()) != {k for k, p in parts.items() if len(p["words"]) > 1}:
        out.append("the drafts don't match the pieces seen in two or more words")
    for key, p in drafts().items():
        name, sides = f"{key[0]} ‘{key[1]}’", [r["side"] for r in p["rests_on"]]
        if ev.hidden("", key[1]) or ev.hidden("", json.dumps([p["says"], p["open"]], ensure_ascii=False)):
            out.append(f"{name}: held back for the test")
        if not (p["says"].strip() and p["open"]) or (p["form"] is None) != (p["sure"] == "none") or p["sure"] not in SURE:
            out.append(f"{name}: needs what it says, what is open, and a form unless none can be drafted")
        out += [f"{name}: {x}" for x in wc.cites_ok(p["cite"])]
        out += [f"{name}: {r['form']} is not recorded there" for r in p["rests_on"] if not _recorded(r, parts.get(key, {"words": {}})["words"])]
        if p["form"] and ("catawba" not in sides or sides.count("woccon") < (1 if p["sure"] == "weak" else 2) or p["sure"] == "outside" and "siouan" not in sides):
            out.append(f"{name}: too little behind it to be ‘{p['sure']}’")
        there = [f["form"] for f in load().get(key, {"forms": []})["forms"] if f["level"] == "proto_catawban"]
        if p["published"] != (p["form"] is not None and same(p["form"]) in map(same, there)) or there and not p["published"]:
            out.append(f"{name}: a published Proto-Catawban form comes first, and only that is marked published")
    return out


if __name__ == "__main__":
    bad = problems() + draft_problems()
    print("\n".join(bad) or f"{len(load())} pieces with a published older form: every form is in its source; {sum(bool(p['form']) for p in drafts().values())} of {len(drafts())} pieces have a draft")
    raise SystemExit(bool(bad))
