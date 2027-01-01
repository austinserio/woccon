"""The approved Woccon rules, as the one source the word engine works from.

    rules()            # {id: Rule}: every sound rule, grammar, pronunciation and cultural note, and structured section
    readings()         # how the engine applies them to sounds (woccon_language/rule_use.json, `sounds`)
    problems()         # [] or what must be settled before any word is suggested

The rule text lives in the database files and is never copied into code. rule_use.json says what each rule does to
a word. Take a rule out of the database and its effect goes too; change its wording and the engine stops until
someone has read it again (`python -m woccon_reconstruction.rule_base --accept` records the new reading).
"""
from __future__ import annotations

import functools
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

LANG = Path(__file__).resolve().parents[1] / "woccon_language"
REGISTRY = LANG / "correspondences/registry.json"
NOTES = LANG / "rules_unified.json"
USE = LANG / "rule_use.json"
SECTIONS = ("phonology", "morphology", "numeral_patterns", "lexical_semantics", "syntax", "dialects")


@dataclass(frozen=True)
class Rule:
    id: str
    text: str
    woccon: str = ""        # sound rules only: the Woccon side and the Catawba side
    catawba: str = ""
    where: str = ""
    status: str = ""

    @property
    def seen(self):
        """Changes when anything in the rule changes."""
        return hashlib.sha1("|".join((self.text, self.woccon, self.catawba, self.where, self.status)).encode()).hexdigest()[:10]


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _sections(notes):
    """Structured sections, one rule per named process or heading."""
    for top in SECTIONS:
        body = notes.get(top) or {}
        for name, part in ({p["name"]: p for p in body} if isinstance(body, list) else body).items():
            if name == "phonological_processes":
                for p in part:
                    yield f"section_{top}_{p['process'].split(' (')[0].replace(' ', '_')}" + ("_other_way" if "other way" in p["process"] else ""), p
            else:
                yield f"section_{top}_{name}", part


@functools.lru_cache(None)
def rules():
    out = {}
    def add(r):
        if r.id in out and out[r.id] != r:
            raise ValueError(f"two rules share the id {r.id}")
        out[r.id] = r
    for r in _read(REGISTRY)["rules"]:
        add(Rule(r["id"], (r.get("provenance_text") or r.get("notes") or "").strip(), r.get("lhs") or "", r.get("rhs") or "",
                 r.get("environment") or "", r.get("correspondence_status") or ""))
    notes, known = _read(NOTES), {r.text for r in out.values()}
    for kind, short in (("grammar", "grammar"), ("pronunciation", "pron"), ("cultural", "culture")):
        for n in notes[f"community_{kind}_notes"]:
            if n["text"].strip() not in known:
                add(Rule(f"{short}_{hashlib.sha1(n['text'].encode()).hexdigest()[:8]}", n["text"].strip()))
    for key, part in _sections(notes):
        add(Rule(key, json.dumps(part, ensure_ascii=False, sort_keys=True)))
    return out


@functools.lru_cache(None)
def use():
    return _read(USE)


def placed():
    """{rule id: where it is used}, one entry per mention outside `sounds`."""
    u = use()
    out = [(r, "sounds") for s in u["sounds"] for r in s["rules"]]
    out = list(dict.fromkeys(out))                       # a rule may stand behind several sounds
    out += [(r, a["id"]) for a in u["ask"] for r in a["rules"]]
    out += [(r, "rating") for r in u["rating"]["rules"]]
    out += [(r, "aside") for a in u["aside"] for r in a["rules"]]
    return out


def readings():
    """The sound readings whose rules are still in the database, each with only those rules."""
    out = []
    for s in use()["sounds"]:
        have = [r for r in s["rules"] if r in rules()]
        if have or not s["rules"]:          # no rules listed: a reviewed decision, or a step marked `outside`
            out.append({**s, "rules": have})
    return out


@functools.lru_cache(None)
def problems():
    all_, at = rules(), placed()
    names = [r for r, _ in at]
    bad = [f"rule {r} is in the database but nobody has said how it is used" for r in all_ if r not in names]
    bad += [f"rule {r} is placed but no longer in the database" for r in dict.fromkeys(names) if r not in all_]
    bad += [f"rule {r} is placed twice" for r in {r for r in names if names.count(r) > 1}]
    seen = use()["seen"]
    bad += [f"rule {r.id} changed since it was last read: {r.text[:80]}" for r in all_.values() if seen.get(r.id) != r.seen]
    return bad


def main():
    if "--accept" in sys.argv:
        u = _read(USE)
        new = {r.id: r.seen for r in rules().values()}
        for i in sorted(set(new) | set(u.get("seen", {}))):
            if u.get("seen", {}).get(i) != new.get(i):
                print("recorded", i, rules()[i].text[:90] if i in new else "(gone)")
        u["seen"] = dict(sorted(new.items()))
        USE.write_text(json.dumps(u, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        use.cache_clear()
    bad = problems()
    print("\n".join(bad) or f"all {len(rules())} rules are placed and read")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
