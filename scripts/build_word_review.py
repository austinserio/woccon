#!/usr/bin/env python3
"""Write woccon_language/word_review.json, the list the portal's Reconstruction page shows.

    python scripts/build_word_review.py           # write it
    python scripts/build_word_review.py --check   # stop if the file is out of date

The live site doesn't have the files that say which words are held back for the locked test, so the list is made here,
where they are. It stops if a held-back word would be shown. Run it again after changing part_inventory.json,
piece_matches.json, piece_older_forms.json, piece_older_drafts.json, word_parts.json, word_divisions.json, lawson_print.json, suggested_words.json, the rules or the spelling key.
"""
import collections
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from woccon_reconstruction import evidence as ev, lawson_spelling as ls, part_inventory as pi, piece_matches as pm, piece_older as po, rule_base, word_case, word_parts as wp  # noqa: E402

OUT = ev.LANG / "word_review.json"
STANDING = {"two or more words": "Found in two or more of Lawson's words", "one word": "Found in one of Lawson's words", "community": "From the community word list or guide"}


def held_back():
    words = [(f, g) for f, g, _ in ev.woccon()] + [(w["lawson"], w["gloss"]) for w in wp.published().values()]
    return {b for b in {ev.bare(f) for f, g in words if ev.hidden(f, g)} | ev.locked()[1] if len(b) > 3}


def names_held_back(text, held):
    t = re.findall(r"[^\W\d_]+(?:[-'][^\W\d_]+)*", text)
    return any(ev.bare(" ".join(t[i:i + n])) in held for n in (1, 2, 3) for i in range(len(t) - n + 1))


def readable(x):
    """Our own codes taken out of what people read: sources by name, no rule ids or file names."""
    if isinstance(x, list):
        return [readable(i) for i in x]
    x = re.sub(r"\bsiebert_cards:(\d+)", r"Siebert's card \1", x)
    x = re.sub(r"\btaukchiray_dict:(\d\d)_0*(\d+)", r"Taukchiray's dictionary, folder \1, picture \2", x)
    x = re.sub(r"\b([a-z]+[a-z_]*(?:\d{4}[a-z]?)?):([\w-]+)", lambda m: f"{word_case.data()['sources'][m[1]].split(',')[0]}, {m[2]}" if m[1] in word_case.data()["sources"] else m[0], x)
    x = re.sub(r" \((?:grammar_\w+|\w+\.py)\)", "", x)
    return re.sub(r"\b[Tt]he rule grammar_\w+", "An approved rule", x)


def lines(x, name=""):
    """A structured rule as short lines, one for each thing it lists."""
    if isinstance(x, dict) and any(isinstance(v, (dict, list)) and v for v in x.values()):
        return [l for k, v in x.items() if v not in ("", [], {}, None) for l in lines(v, k.replace("_", " "))]
    if isinstance(x, list) and any(isinstance(i, dict) for i in x):
        return [f"{name}: {plain(i)}" if name else plain(i) for i in x]
    return [f"{name}: {plain(x)}" if name else plain(x)]


def plain(x):
    """The structured rules as a sentence or two in place of raw JSON."""
    if isinstance(x, dict):
        return "; ".join(f"{k.replace('_', ' ')}: {plain(v)}" for k, v in x.items() if v not in ("", [], {}, None))
    return ", ".join(map(plain, x)) if isinstance(x, list) else str(x)


def rule(r, held):
    t = rule_base.rules()[r].text
    if names_held_back(t, held):
        return {"id": r, "text": "This rule names a word we are holding back for a test, so its text isn't shown here."}
    try:
        t = "\n".join(lines(json.loads(t)))
    except ValueError:
        pass
    return {"id": r, "text": t}


def where(c):
    s, page = c.split(":", 1)
    return s, re.sub(r"^(\d\d)_0*(\d+)$", r"folder \1, picture \2", re.sub(r"n(\d+)_p0*(\d+)", r"item \1, picture \2", page))


def cite(c):
    s, page = where(c)
    return {"where": page, "source": word_case.data()["sources"][s]}


def short(cites):
    """'Rudes 2000:230, 231; Siebert card 72'."""
    got = collections.OrderedDict()
    for c in cites:
        s, page = where(c)
        full = word_case.data()["sources"][s]
        m = re.match(r"(.*?\d{4}\]?)[,. ]", full)
        got.setdefault({"siebert_cards": "Siebert card", "siebert_notes": "Siebert, Vocabulary Notes, picture", "siebert_ling_notes": "Siebert, handwritten notes,", "siebert1945a": "Siebert 1945, Part I", "siebert1945b": "Siebert 1945, Part II", "taukchiray_dict": "Taukchiray's dictionary"}.get(s, m[1] if m else full), []).append(page)
    return "; ".join(n if p == ["list"] else f"{n}{' ' if n == 'Siebert card' or n.startswith('Siebert,') or p[0].startswith('entry') else ', ' if p[0].startswith('folder') else ':'}{', '.join(p)}" for n, p in got.items())


def tidy(gloss):
    """A card's meaning without its own numbering and part-of-speech notes."""
    g = re.sub(r"^(?:\((?:N\.?|NOUN|adj\.?|\d|S\. \d\.|Pl\. \d\.|his)\)[\s-]*)+", "", gloss, flags=re.I)
    g = re.sub(r"^(?:Pl\. )?\d\. |^- ", "", g)
    g = re.sub(r"\s*\((?:N\.?|adj\.?|imper\.)\)|\s*\(\d\)", lambda m: ";" if m[0].strip()[1].isdigit() else "", g, flags=re.I).strip(" .;")
    g = re.sub(r",;", ";", g).replace("; -", ";")
    g = re.sub(r"^thy\b", "your", g)
    g = g.lower() if g.isupper() or re.fullmatch("[A-Z][a-z]+", g) and g != "Indian" else g
    return g if len(g) < 90 else re.split(r"[;(]", g[:90])[0].strip(" ,") if re.search(r"[;(]", g[:90]) else g[:87].rsplit(" ", 1)[0] + "…"


def compare(p):
    """The Catawba and Saraw words beside a piece: only what piece_matches.json points at, read from the records themselves."""
    m = pm.load()[pm.key(p)]
    got = [(pm.record(f), f["cite"]) for f in m["forms"]]
    more = [c for c in m["cite"] if c not in {c for _, c in got}]
    # these books pass on other people's records, so the person who wrote the word down is named
    by = lambda r, f: f"{(f.get('by') or r['who'].split(',')[0]).split(' 1')[0]}, in {short([f['cite']])}" if f["cite"].split(":")[0] in ("taukchiray_dict", "shea1984") else short([f["cite"]])
    return {"answer": m["answer"], "label": pm.ANSWERS[m["answer"]], "says": readable(m["says"]), "against": readable(m["against"]), "more_cites": short(more),
            "forms": [{"form": r["form"], "gloss": tidy(r["gloss"]), "dialect": r["dialect"] or "", "why": readable(r["why"]), "checked": r["checked"], "cites": by(r, f)} for (r, _), f in zip(got, m["forms"])],
            "no_saraw": bool(got) and not any(r["dialect"] in ("saraw", "saraw_speaker") for r, _ in got)}


def older(p):
    """Published older forms for a piece, nearest to Woccon first; None where nobody has published one."""
    o = po.load().get(pm.key(p))
    return o and {"forms": [{"level": po.LEVELS[l], "form": f["form"], "by": short([f["cite"]])} for l in po.LEVELS for f in o["forms"] if f["level"] == l],
                  "says": readable(o["says"]), "open": readable(o["open"]), "cites": short(o["cite"])}


def draft(p):
    """Our own draft of the older form, kept apart from what scholars published; None for a piece seen in only one word."""
    d = po.drafts().get(pm.key(p))
    kind = {"woccon": "Lawson", "catawba": "Catawba, written down later", "early": "Catawba, early lists", "siouan": "Siouan"}
    seen = lambda side: [{"form": r["form"], "by": "" if side == "woccon" else f"{r['by']}, in {short([r['cite']])}" if side == "early" and r["by"].lower() not in r["cite"] else short([r["cite"]])} for r in d["rests_on"] if r["side"] == side]
    return d and {"form": d["form"], "published": d["published"], "sure": po.SURE[d["sure"]], "says": readable(d["says"]), "open": readable(d["open"]), "cites": short(d["cite"]),
                  "rests_on": [{"label": kind[k], "forms": seen(k)} for k in kind if seen(k)]}


def said(x):
    return {"text": readable(x["text"]), "cites": short(x["cite"])}


def piece(p, rows):
    origin = {"woccon": "from Lawson's Woccon", "list": "from Lawson's Woccon list" if p.get("lawson") else "from the community word list", "catawba": "worked out from Catawba"}[p["from"]]
    made = unicodedata.normalize("NFC", "".join(s.options[0] for s, _ in rows))
    out = {"form": made, "means": p["meaning"], "origin": origin, "cites": short(p["cite"]), "why": readable(p["why"]) if p.get("why") else "", "sounds": []}
    if p["from"] != "list":
        for s, _ in rows:
            if p["from"] == "woccon" and s.settled:
                continue
            out["sounds"].append({"sound": s.options[0], "or": [o or "no vowel" for o in s.options[1:]], "why": readable(re.sub(r" \((?:Rudes 2003:)?\d+(?:, \d+)*\)", "", s.why)), "cites": short(s.cite)})
    return out


def needs(w, ids):
    """What has to be agreed before a suggested word is shown: its pieces, and any part that isn't a Woccon piece people can agree on.

    A part that is a whole recorded or listed word needs no agreement. A part worked out from Catawba has nobody's agreement."""
    out = {"pieces": [], "no_piece": []}
    for p in w["parts"]:
        if "piece" not in p:
            if p["from"] != "catawba":
                raise SystemExit(f"suggested word {w['id']}: say which piece {p['form']!r} is, or that it is a whole word")
            out["no_piece"].append(f"{p['form']}: {p['meaning']}")
        elif p["piece"] != "whole word" and ids[tuple(p["piece"])] not in out["pieces"]:
            out["pieces"].append(ids[tuple(p["piece"])])
    return out


def suggested():
    """The suggested words with their evidence. A word that is only the Catawba word is never offered."""
    out, answer = [], {"used": "Used", "possible": "Possible, not used", "no": "Doesn't apply"}
    for w in word_case.words():
        c = word_case.build(w)          # stops on any uncited step
        if c["held"]:
            continue
        r = c["rating"]
        out.append({"id": f"suggest:{w['id']}", "kind": "suggest", "title": f"*{c['form']}", "sub": w["gloss"],
                    "how": "Built from recorded Woccon words" if w["kind"] == "newly built" else "Worked back from Catawba, then forward through the Woccon rules",
                    "confidence": r["overall"][0], "ratings": [{"name": n, "level": r[k][0], "why": r[k][1]} for n, k in (("Overall", "overall"), ("Woccon said it this way" if w["kind"] == "newly built" else "Woccon used this word", "used"), ("If so, it's spelled right", "sounds"))],
                    "summary": said(w["summary"]), "pieces": [piece(p, rows) for p, rows in c["parts"]],
                    "supports": [said(x) for x in w["for"]], "counts_against": [said(x) for x in w["against"]], "would_change": readable(w["would_change"]),
                    "more": [{"name": n, "items": x} for n, x in (
                        ("Why it was built, not worked back", [said(w["tried"])] if w.get("tried") else []),
                        ("What Woccon shows about joining them", [said(w["woccon_pattern"])] if w.get("woccon_pattern") else []),
                        ("What stands first", [said(w["order"])] if w.get("order") else []),
                        ("The other way: built from Woccon words", [said(w["built_instead"])] if w.get("built_instead") else []),
                        ("Does Catawba agree?", [said(w["catawba_pattern"])] if w.get("catawba_pattern") else []),
                        ("Other Woccon patterns checked", [{"text": f"{a['says']}. {answer[w['rules'][a['id']]['answer']]}. {readable(w['rules'][a['id']]['text'])}", "cites": short(w["rules"][a["id"]]["cite"])} for a in word_case.asks(w)]),
                        ("Where it is written down", [{"text": f"{x['form']} ‘{x['gloss']}’, {x.get('language', 'Catawba')}, {x['who']}; {word_case.CHECKED[x['checked']]}", "cites": short(x["cite"])} for x in w["records"]]),
                        ("Siouan relatives", [said(w["siouan"])]),
                        ("Also found, and why it isn't used", [said(x) for x in w.get("considered", [])])) if x]})
    return out


def sounds():
    count, seen = ls.key()
    vowel = lambda s: ls.plain(s) in ls.VOWELS
    out = []
    for s in sorted((s for s in count if s != "stray"), key=lambda s: (vowel(s), ls.plain(s), len(unicodedata.normalize("NFD", s)), s)):
        rows = [{"letters": x or "not written", "count": n, "words": sorted(set(seen[s, x]))[:6]} for x, n in count[s].most_common()]
        out.append({"id": f"sound:{s}", "kind": "sound", "title": s, "sub": "vowel" if vowel(s) else "consonant", "total": sum(count[s].values()), "spellings": rows})
    return out


def spellings():
    """{plain spelling: how the page shows the word}: Rebecca Fecher's English-Woccon spelling first, and what was printed in 1709 where that differs."""
    out = {}
    for w in ev.read(ev.LANG / "lawson_print.json")["words"]:
        known = {ev.bare(x) for x in (w["sheet"], w["printed"] or w["ours"])}
        printed = "not in Lawson's list" if not w["printed"] else f"1709 print: {w['printed']}" if w["printed"].lower() != w["sheet"].lower() else ""
        if ev.bare(w["ours"]) not in known:
            printed += f"{'; ' if printed else ''}Rudes reads {w['ours']}"
        for x in (w["ours"], w["sheet"], *w.get("also", [])):
            if out.setdefault(ev.bare(x), (w["sheet"], printed)) != (w["sheet"], printed):
                raise SystemExit(f"lawson_print.json: {x} is there twice")
    return out


def divisions(parts):
    """{plain spelling: how the word is cut up}, each part with its letters, its meaning and the entry it has on the page; `open` is a part nobody has explained.

    Stops if the letters don't add up to the word, or if this and the inventory disagree on which pieces a word holds."""
    S, out, bad = spellings(), {}, []
    has = collections.defaultdict(list)
    for p, i in zip(pi.parts(), parts):
        for w, x in p["words"].items():
            has[ev.bare(w)].append((p["piece"], x, i))
    for d in ev.read(ev.LANG / "word_divisions.json")["words"]:
        w = ev.bare(d["lawson"])
        here, used, row = {n: (x, i) for n, x, i in has.pop(w, [])}, set(), []
        if "".join(p["letters"] for p in d["parts"]) != S[w][0]:
            bad.append(f"{d['lawson']}: the parts don't add up to {S[w][0]}")
        for p in d["parts"]:
            letters = p["letters"].strip(" -")
            if "piece" in p:
                if p["piece"] not in here:
                    bad.append(f"{d['lawson']}: {p['piece']} isn't in the inventory for this word")
                    continue
                x, i = here[p["piece"]]
                if w == ev.bare(S[w][0]) and not (x and ev.bare(x) in ev.bare(letters)):
                    bad.append(f"{d['lawson']}: the inventory has {x or 'no letters'} for {p['piece']}, not {letters}")
                used.add(p["piece"])
                row.append({"letters": letters, "means": i["sub"], "id": i["id"], "open": False})
            else:
                row.append({"letters": letters, "means": p.get("means", ""), "id": f"rest:{w}:{ev.bare(letters)}" if p.get("open") else "", "open": bool(p.get("open"))})
        unseen = d.get("unseen", [])
        if set(here) != used | set(unseen) or any(here[n][0] for n in unseen if n in here):
            bad.append(f"{d['lawson']}: the inventory has {sorted(here)}")
        if any(p["open"] for p in row) != bool(d.get("says") and d.get("cite")):
            bad.append(f"{d['lawson']}: a part nobody has explained needs what is known and its source")
        out[w] = {**d, "row": row, "unseen": [{"form": n, "means": here[n][1]["sub"], "id": here[n][1]["id"]} for n in unseen if n in here]}
    bad += [f"{w}: not divided in word_divisions.json" for w in has]
    if bad:
        raise SystemExit("word_divisions.json: " + "; ".join(bad))
    return out


def heading(p):
    """(the piece as Woccon words spell it, its other spellings): the community's spelling where Lawson's words have it, else the one seen most."""
    seen = collections.Counter(ev.bare(w["letters"]) for w in p["words"] if w["letters"])
    if not seen:
        return "", []
    ours = [x.strip() for x in re.split(r"[/,]", p["community"]) if ev.bare(x) in seen]
    top = ours[0].strip("-") if ours else min(seen, key=lambda x: (-seen[x], len(x)))
    mark = {"ending": "-{}", "opening": "{}-"}.get(p["place"], "{}").format
    return mark(top), [mark(x) for x in seen if x != ev.bare(top)]


def respell(sections, D):
    """Puts those spellings on the page. Done after the versions are worked out: a new spelling of the same word doesn't undo an answer."""
    S, pieces = spellings(), {i["id"]: i for s in sections if s["id"] == "parts" for i in s["items"]}

    def of(w):
        if ev.bare(w) not in S:
            raise SystemExit(f"{w} is on the page: add its 1709 and English-Woccon spellings to lawson_print.json")
        return S[ev.bare(w)]
    lead = {"lead:" + "+".join(ev.bare(w) for w in l["lawson"]): l["lawson"] for l in wp.leads()}
    for i in (i for s in sections for i in s["items"]):
        if i["kind"] in ("word", "lead"):
            got = [of(w) for w in lead.get(i["id"], [i["title"]])]
            i["title"], i["print"] = ", ".join(f for f, _ in got), "; ".join(p for _, p in got if p)
        elif i["kind"] in ("part", "rest"):
            if i["kind"] == "part":
                i["heading"], i["also"] = heading(i)
            i["words"] = [{"form": of(w["lawson"])[0], "print": of(w["lawson"])[1], "gloss": w["gloss"], "parts": D[ev.bare(w["lawson"])]["row"], "unseen": D[ev.bare(w["lawson"])]["unseen"]} for w in i["words"]]
            for r in (i.get("draft") or {"rests_on": []})["rests_on"]:
                if r["label"] == "Lawson":
                    r["forms"] = [{"form": of(f["form"])[0], "by": of(f["form"])[1]} for f in r["forms"]]
        elif i["kind"] == "relative":
            i["heading"] = pieces[i["part"]]["heading"]
        elif i["kind"] == "sound":
            for r in i["spellings"]:
                r["words"] = [f + (f" ({p})" if p else "") for f, p in map(of, r["words"])]


RELATIVES = ("possible", "changed", "same", "other")      # the order they are asked in: least settled first, then those where Catawba uses another word


def build():
    held = held_back()
    if pm.problems():
        raise SystemExit("piece_matches.json: " + "; ".join(pm.problems()))
    if po.problems() + po.draft_problems():
        raise SystemExit("older forms: " + "; ".join(po.problems() + po.draft_problems()))
    means = {ev.bare(f): g for f, g, _ in ev.woccon()} | {ev.bare(s["lawson_form"]): s["gloss"] for s in ev._sets() if s.get("lawson_form")} | {k: w["gloss"] for k, w in wp.published().items()}
    parts = [{"id": f"part:{p['kind']}:{ev.bare(p['piece']) or p['piece']}:{'-'.join(ev.terms(p['means'])[:3]) or p['means'][:20]}", "kind": "part", "title": p["piece"], "sub": p["means"], "place": p["kind"],
              "standing": STANDING[pi.standing(p)], "words": [{"lawson": w, "gloss": means.get(ev.bare(w), ""), "letters": x} for w, x in p["words"].items()], "community": p["community"],
              "note": readable(p.get("note", "")), "building": p["use"] == "yes", "rules": [rule(r, held) for r in p["rules"]], "cites": [cite(c) for c in pi.cites(p)], "catawba": compare(p), "older": older(p), "draft": draft(p)} for p in pi.parts()]
    joins = [{"id": f"join:{j['rules'][0]}", "kind": "join", "title": j["says"], "sub": "", "rules": [rule(r, held) for r in j["rules"]]} for j in ev.read(pi.FILE)["joining"]]
    leads = [{"id": "lead:" + "+".join(ev.bare(w) for w in l["lawson"]), "kind": "lead", "title": ", ".join(l["lawson"]), "sub": ", ".join(l["gloss"]), "claim": readable(l["claim"]), "against": readable(l["against"]),
              "chance": readable(l["chance"]), "settle": readable(l["would_settle"]), "cites": [cite(c) for c in l["rests_on"]]} for l in wp.leads()]
    by = collections.defaultdict(list)
    for l, x in zip(wp.leads(), leads):
        for w in l["lawson"]:
            by[ev.bare(w)].append(x["id"])
    words = [{"id": f"word:{ev.bare(f)}", "kind": "word", "title": f, "sub": g, "leads": by[ev.bare(f)]} for f, g in sorted(wp.unexplained(), key=lambda w: w[1].lower())]
    D = divisions(parts)
    rests = [{"id": p["id"], "kind": "rest", "title": p["letters"], "sub": "", "words": [{"lawson": d["lawson"], "gloss": means[w]}], "known": readable(d["says"]), "cites": [cite(c) for c in d["cite"]], "leads": by[w]}
             for w, d in D.items() for p in d["row"] if p["open"]]
    # the same pieces, asked only about their Catawba match; a piece held back for the test isn't asked about
    relatives = [{"id": "relative:" + p["id"].removeprefix("part:"), "kind": "relative", "title": p["title"], "sub": p["sub"], "part": p["id"], "match": p["catawba"]["answer"]}
                 for a in RELATIVES for p in parts if p["catawba"] and p["catawba"]["answer"] == a]
    sections = [{"id": "suggested", "label": "Suggested words", "items": suggested()}, {"id": "sounds", "label": "Sounds", "items": sounds()}, {"id": "parts", "label": "Word parts", "items": parts}, {"id": "relatives", "label": "Relatives", "items": relatives}, {"id": "joining", "label": "How parts join", "items": joins},
                {"id": "rests", "label": "Unexplained parts", "items": rests}, {"id": "words", "label": "Unexplained words", "items": words}, {"id": "leads", "label": "Leads", "items": leads}]
    # where reviewers start: pieces seen in two or more of Lawson's words, most words first, those not used for building last
    strongest = [i["id"] for i in sorted((i for i in parts if len(i["words"]) > 1), key=lambda i: (not i["building"], -len(i["words"])))]
    items = [i for s in sections for i in s["items"]]
    evidence = {f"relative:{p['id'].removeprefix('part:')}": {k: p[k] for k in ("words", "catawba")} for p in parts}
    shown = lambda i: json.dumps({k: v for k, v in i.items() if k != "id"} | {"rules": [r["text"] for r in i.get("rules", [])], "leads": []}, ensure_ascii=False)
    twice = [k for k, n in collections.Counter(i["id"] for i in items).items() if n > 1]
    if twice:
        raise SystemExit(f"two items share an id: {twice}")
    for i in items:
        # an answer on a relative is about Lawson's words and the match, so a change in either asks again
        # an older form is built on the piece, so adding one doesn't undo what people said about the piece itself
        i["version"] = hashlib.sha1(json.dumps({k: v for k, v in i.items() if k not in ("older", "draft")} | evidence.get(i["id"], {}), ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    respell(sections, D)
    for i in items:
        if names_held_back(json.dumps(i, ensure_ascii=False), held):
            raise SystemExit(f"{i['id']} would show a word held back for the test")
        if re.search(r"grammar_\w{8}|section_\w+|\w+\.py|[a-z]+\d{4}[a-z]?:\d|siebert_\w+:", shown(i)):
            raise SystemExit(f"{i['id']} would show one of our own codes: {shown(i)[:400]}")
    ids = {pm.key(p): i["id"] for p, i in zip(pi.parts(), parts)}
    return {"pairs": len(ls.pairs()), "strongest": strongest, "needs": {f"suggest:{w['id']}": needs(w, ids) for w in word_case.words() if f"suggest:{w['id']}" in {i["id"] for i in items}}, "sections": sections}


if __name__ == "__main__":
    if not (ev.ROOT / "data/lawson_holdout_split.json").exists():
        raise SystemExit("data/lawson_holdout_split.json is missing, so held-back words can't be told apart")
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("word_review.json is up to date" if ok else "word_review.json is out of date: run scripts/build_word_review.py")
        raise SystemExit(not ok)
    OUT.write_text(text, encoding="utf-8")
    print({s["id"]: len(s["items"]) for s in json.loads(text)["sections"]})
