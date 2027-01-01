"""Catawba and Saraw words to set beside each Woccon word part (woccon_language/piece_matches.json).

    python -m woccon_reconstruction.piece_matches --find "tree" --like yap     # records with that meaning, or that sound
    python -m woccon_reconstruction.piece_matches --check                      # stop if anything in the file doesn't hold up

The file says which records match a part, how well, and what is against it. It only points at records: the meaning, who said the word
and its dialect are taken from the record itself, so a form that isn't in its source can't be shown. Catawba is evidence for comparison,
never a Woccon word. Dialect follows the rule in panel_api/services/catawba_dialect.py: Catawba means Esaw unless a word is marked Saraw.
"""
import argparse
import collections
import functools
import json
import re
import unicodedata

from panel_api.services.catawba_dialect import classify, fold
from panel_api.services.siebert_cards import speaker
from woccon_reconstruction import evidence as ev, part_inventory as pi, word_case

FILE = ev.LANG / "piece_matches.json"
ANSWERS = {
    "same": "Catawba has the same piece",
    "changed": "Catawba has it, with a different shape or meaning",
    "possible": "A possible match, not settled",
    "other": "Catawba uses a different word",
    "none": "No match found",
    "held": "Held back for a test",
}
nfc = lambda s: unicodedata.normalize("NFC", s or "").strip()
key = lambda p: (p["piece"], p["means"])


def _row(form, gloss, cite, who="", dialect=None, why=None, checked=True):
    return {"form": nfc(form), "gloss": nfc(gloss), "cite": cite, "who": who, "dialect": dialect, "why": why or "", "checked": checked}


def _told_by(who):
    """(dialect, why) from Siebert's speaker, as the portal does it (siebert_cards.words)."""
    sally, bob = "Sally" in who, "Bob" in who
    if sally and not bob:
        return "saraw_speaker", "Told to Siebert by Sally Brown, who spoke mostly Saraw but used Esaw words too."
    return ("esaw", "Told to Siebert by Bob Harris, his Esaw speaker.") if bob and not sally else (None, None)


@functools.lru_cache(None)
def records():
    """Every Catawba record we hold, with where it is, who said it and its dialect."""
    out = []
    for f in sorted((ev.LANG / "catawba_staging").glob("*.json")):
        src = next((v for k, v in ev.STAGED.items() if k in f.name), f.stem)
        for e in ev.read(f).get("catawba_entries") or []:
            v = e.get("verification") or {}
            if not (e.get("catawba") and e.get("english")) or v.get("status") in ("not_a_catawba_word", "rejected"):
                continue
            d, why = classify(e["catawba"], e["english"], f.name, e.get("source_image"), e.get("dialect_or_recorder") or "", e.get("source_excerpt") or "")
            out.append(_row(e["catawba"], e["english"], f"{src}:{ev.printed_page(src, e) or '?'}", e.get("speaker") or e.get("dialect_or_recorder") or "", d, why, v.get("status") in ("verified", "reviewed")))
    for pg in ev.notes():
        cite = ":".join(ev.note_cite(pg))
        for e in pg.get("entries", []) + pg.get("sentences", []):
            lang = e.get("language") or ""
            if e.get("form") and e.get("gloss") and re.match("Catawba|Saraw|Esaw|$", lang):
                who = speaker(e.get("speaker") or "")
                named = re.search("Saraw|Esaw", lang)
                d, why = (named[0].lower(), f"Siebert labels it {named[0]}.") if named else classify(e["form"], e["gloss"])
                d, why = (d, why) if d else _told_by(who)
                out.append(_row(e["form"], e["gloss"], cite, who, d, why, e.get("status") not in ("unsure", "one_reading")))
    for e in ev.read(ev.SPECK1913)["words"] if ev.SPECK1913.exists() else []:
        out.append(_row(e["form"], e["english"], f"speck1913:{e['printed_pages'][0]}", checked="[?]" not in e["form"]))
    for e in ev.read(ev.DICTIONARY) if ev.DICTIONARY.exists() else []:
        text = " ".join([e["collector"], *e["english"], *e["headings"]])
        named = set(re.findall("Saraw|Esaw", text))
        d, why = classify(e["form"], "; ".join(e["english"]))
        if not d and len(named) == 1:
            d, why = next(iter(named)).lower(), "Taukchiray labels it so."
        out.append(_row(e["form"], "; ".join(e["english"]) or "; ".join(e["headings"]), f"taukchiray_dict:{e['pages'][0]}", e["collector"].strip("()\" "), d, why, e["status"] != "unsure"))
    for w in ev.dialects()[0]:
        for d in ("esaw", "saraw"):
            out += [_row(w[d], w["gloss"], c, "", d, "Siebert or Rudes sets the two dialects side by side.") for c in w["cite"]]
    for e in ev.read(FILE)["printed"] if FILE.exists() else []:      # Catawba as Rudes and Carter print it, read off their pages
        who = e.get("who") or ("Rudes" if e["cite"].startswith("rudes") else "Carter, from Speck's texts")
        out.append(_row(e["form"], e["gloss"], e["cite"], who, e.get("dialect"), "Rudes labels it so." if e.get("dialect") else ""))
    return out


@functools.lru_cache(None)
def _at():
    out = collections.defaultdict(list)
    for r in records():
        out[r["cite"], r["form"]].append(r)
    return out


def find(meanings=(), like=()):
    """Records with one of the meanings, or whose letters hold one of the strings. Words held back for the test are left out."""
    want = [ev.terms(m) for m in meanings]
    got = {}
    for r in records():
        by_meaning = max((ev._near(r["gloss"], w) for w in want), default=0)
        by_sound = any(re.search(x, fold(r["form"])) for x in like)
        if (by_meaning or by_sound) and not ev.hidden("", r["gloss"]):
            got.setdefault((r["form"], r["gloss"].lower()), (by_meaning, r, []))[2].append(r["cite"])
    return sorted(got.values(), key=lambda x: (-x[0], x[1]["gloss"].lower(), x[1]["form"]))


def load():
    return {key(p): p for p in ev.read(FILE)["pieces"]} if FILE.exists() else {}


def record(ref):
    """The record a {form, cite} in the file points at: the one with the stated meaning if a page has several."""
    got = _at().get((ref["cite"], nfc(ref["form"])), [])
    return next((r for r in got if not ref.get("gloss") or r["gloss"] == nfc(ref["gloss"])), None)


def problems():
    out, have, said = [], {key(p) for p in pi.parts()}, load()
    out += [f"{p} ‘{m}’: no Catawba answer yet" for p, m in have - set(said)] + [f"{p} ‘{m}’: not a piece in the inventory" for p, m in set(said) - have]
    if len(said) != len(ev.read(FILE)["pieces"]):
        out.append("a piece is listed twice")
    for (piece, means), p in said.items():
        name = f"{piece} ‘{means}’"
        if p["answer"] not in ANSWERS:
            out.append(f"{name}: {p['answer']!r} is not an answer")
        if p["answer"] in ("same", "changed", "possible", "other") and not p["forms"]:
            out.append(f"{name}: no Catawba record given")
        if p["answer"] in ("none", "held") and p["forms"]:
            out.append(f"{name}: records given for an answer that has none")
        if p["answer"] == "possible" and not p["against"]:
            out.append(f"{name}: a possible match has to say what is against it")
        if not p["says"].strip():
            out.append(f"{name}: no explanation")
        if p["answer"] != "held" and ev.hidden("", means):
            out.append(f"{name}: this meaning is held back for the test")
        for f in p["forms"]:
            r = record(f)
            if not r:
                out.append(f"{name}: {f['form']} is not at {f['cite']}")
            elif ev.hidden("", r["gloss"]):
                out.append(f"{name}: {f['form']} touches a word held back for the test")
        for c in word_case.cites_ok(p["cite"]) if p["answer"] in ("same", "changed", "possible") or p["cite"] else []:
            out.append(f"{name}: {c}")
        cited = {f["cite"] for f in p["forms"]} | set(p["cite"])
        out += [f"{name}: {x}" for c in cited for x in word_case.cites_ok([c])]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--find", action="append", default=[]); ap.add_argument("--like", action="append", default=[]); ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        bad = problems()
        print("\n".join(bad) or f"{len(load())} pieces: every record is in its source")
        raise SystemExit(bool(bad))
    for near, r, cites in find(a.find, a.like):
        print(f"{near} {r['form']} ‘{r['gloss'][:90]}’ {r['dialect'] or '-'} | {r['who'][:40]} | {', '.join(dict.fromkeys(cites))[:110]}{'' if r['checked'] else ' | not double-checked'}")
