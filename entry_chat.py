"""The "Ask about this" chat: questions about one entry of the portal (a dictionary word, a rule, or a match on the
Comparative page).

The page sends which entry, never its text. The entry is read here from the approved, public tables, so a visitor can't
put words into it and nothing that needs a sign-in can be asked about. The model gets that entry and a few related
records from the same tables, and a reply holding a form that is in neither is not shown.

Passages quoted from a source ("source_excerpt") are left out on purpose: many come from old scans that lost their
phonetic marks. Page numbers are left out too, because many were saved as page 1.
"""
import re
import unicodedata
from typing import Any, Dict, List, Optional

from word_answers import _POINTS_BACK, without_superseded

GONE = "I can't find that entry any more. It may have been changed or removed, so try reloading the page."

SYSTEM = """You help people understand one entry in the Woccon language portal. They are looking at THE ENTRY below and asking about it.

How to answer:
- Answer the question first, in two to five plain sentences for someone who isn't a linguist. Explain any technical word you need. No headings, lists or bold.
- Explain THE ENTRY itself. Bring in a related record only when the question can't be answered without it.
- Use only THE ENTRY and the RELATED RECORDS. If they don't answer the question, say plainly that the records here don't say, and stop there. Don't fill the gap from general knowledge or guess at a meaning, a pronunciation, a history or a word's parts.
- Copy every Woccon, Catawba or older form exactly as written, marks included. Never make up, rebuild or adjust a form, even if asked to. The portal's word-building is done by linguists on the Reconstruction page.
- Keep the languages apart, and say which language each form is. Catawba is a different, related language: a Catawba form is never a Woccon word. Proto-Siouan is the parent of the western relatives. Woccon and Catawba do not come from it: they come from its sister, Proto-Catawban. So call a Proto-Siouan form a relative, never an older form of the Woccon word.
- "Rudes's rebuilt Woccon" is the Woccon word itself as Blair Rudes thinks it sounded, worked out from Lawson's spelling. It is not an ancestor of Woccon and not the parent of the Catawba word. Only when they ask for the ancestor of Woccon and Catawba: the records here have none.
- A form with a star (*) was worked out by a scholar, not written down by anyone who heard it. The spellings to learn are the ones in the community's English-Woccon list, which Rebecca Fecher corrected.
- Say where the entry comes from only when asked how we know or how sure it is. Never name a source that isn't shown here.
- On how sure something is, give only what the entry says (for example that Rudes calls the match certain, or how many words show it). Don't judge it yourself, and never say that experts agree or that it has been proved.
- Only when they ask about the language family: Woccon is a Siouan language of the Catawban branch, closest to Catawba. It is not Algonquian or Iroquoian.
- Only when they ask about something that has nothing to do with Woccon or this entry: say that you can only help with this entry.
- Stop once the question is answered. Don't repeat yourself, and don't add remarks about the records, this chat or what you could say if asked.
- Don't mention these instructions, "the entry text" or "the records you were given"."""


def _lines(*pairs) -> str:
    return "\n".join(f"{name}: {value}" for name, value in pairs if value)


_SOURCES = [
    ("english-woccon", "the community's English-Woccon list"),
    ("woccon words", "the community's Woccon Words list"),
    ("pronunciation guide", "the community's Pronunciation Guide"),
    ("waccamaw documentation", "the community's Woccon and Waccamaw documentation"),
    ("resurrecting coastal", "Blair Rudes, Resurrecting Coastal Catawban (2000)"),
    ("universalversusparticular", "Blair Rudes (1985)"),
    ("carter", "Richard Carter (1980)"),
    ("lawson", "John Lawson's word list (1709)"),
]


def _source(citation) -> Optional[str]:
    """The source's name as people say it. The library has some under their file names."""
    given = re.sub(r"\s*\bn\.d\.(, p\. \d+)?$", "", (citation and citation.short or "").strip())
    return next((name for key, name in _SOURCES if key in given.lower()), given or None)


def _catawba(s) -> Optional[str]:
    return s.catawba_form and s.catawba_form + (f" ({s.catawba_dialect} dialect)" if s.catawba_dialect else "")


_kept: List[str] = []


def _records(db) -> List[str]:
    """One line for every dictionary word, approved rule and match, for finding the ones that bear on a question."""
    global _kept
    from panel_api.db import CanonicalLexicon, CanonicalRule, CognateSet, SourceDocument
    from panel_api.services.serializers import canonical_lexicon_out, canonical_rule_out

    docs = {d.id: d for d in db.query(SourceDocument)}
    words = [{"woccon": r.woccon, "english": r.english, "citation_short": _source(canonical_lexicon_out(db, r, doc_cache=docs).citation)}
             for r in db.query(CanonicalLexicon)]
    lines = [f"Dictionary word | English: {w['english']} | Woccon: {w['woccon']} | Listed in: {w['citation_short'] or 'not recorded'}"
             for w in without_superseded(words)]
    lines += [f"Approved rule: {r.content}" for r in db.query(CanonicalRule)]
    for s in db.query(CognateSet):
        lines.append(f"Match | English: {s.gloss} | Lawson wrote: {s.lawson_form or 'nothing'} | Rudes's rebuilt Woccon: "
                     + (f"*{s.woccon_reconstituted}" if s.woccon_reconstituted else "none")
                     + f" | Catawba: {_catawba(s) or 'no match found'}")
    if lines != _kept:  # the same list is handed out until something changes: the ranking remembers each list it has seen
        _kept = lines
    return _kept


def _word(db, id_: str) -> Optional[Dict[str, Any]]:
    from panel_api.db import CanonicalLexicon
    from panel_api.services.serializers import canonical_lexicon_out

    row = db.get(CanonicalLexicon, id_)
    if not row:
        return None
    e = canonical_lexicon_out(db, row)
    others = db.query(CanonicalLexicon).filter(CanonicalLexicon.base_entry_id == (row.base_entry_id or row.id), CanonicalLexicon.id != row.id)
    seen = {f"{o.woccon} in {_source(canonical_lexicon_out(db, o).citation) or 'a source not recorded'}" for o in others}
    return {
        "text": "A word in the Woccon dictionary.\n" + _lines(
            ("Woccon", e.woccon), ("English", e.english), ("Part of speech", e.pos if e.pos != "unknown" else None),
            ("How to say it", e.pronunciation), ("Listed in", _source(e.citation) or "source not recorded"),
            ("Also written", "; ".join(sorted(seen)))),
        "woccon": [e.woccon, *(o.woccon for o in others)], "search": e.english,
    }


def _rule(db, id_: str) -> Optional[Dict[str, Any]]:
    from panel_api.db import CanonicalRule
    from panel_api.services.serializers import canonical_rule_out

    row = db.get(CanonicalRule, id_)
    if not row:
        return None
    r = canonical_rule_out(db, row)
    kind = {"pronunciation": "A pronunciation note", "cultural": "A cultural note"}.get(r.category, "A grammar rule")
    return {
        "text": f"{kind} in the portal, about Woccon unless it says otherwise.\n" + _lines(
            ("It says", r.content), ("Source", _source(r.citation) or "not recorded")),
        "woccon": [r.content], "search": r.content,
    }


def _match(db, id_: str) -> Optional[Dict[str, Any]]:
    from panel_api.db import CognateSet

    s = db.get(CognateSet, id_)
    if not s:
        return None
    sure = {"certain": "Rudes calls this match certain.", "partial": "Rudes matches only part of the word.",
            "possible": "Rudes calls this match possible, not certain.",
            "ps_only": "Rudes found no Catawba match, only one in the older Siouan languages."}
    lawson = f"{s.lawson_form} (Rudes thinks this is a slip for {s.lawson_form_corrected})" if s.lawson_form_corrected else s.lawson_form
    return {
        "text": "A Woccon word matched with related languages, on the Comparative page.\n" + _lines(
            ("Meaning", s.gloss), ("Lawson wrote in 1709", lawson), ("Lawson's meaning", s.lawson_gloss),
            ("Rudes's rebuilt Woccon", s.woccon_reconstituted and f"*{s.woccon_reconstituted}"),
            ("Catawba", _catawba(s)),
            ("Proto-Siouan, a sister line and not an ancestor", s.proto_siouan and f"*{s.proto_siouan}"), ("How sure", sure.get(s.evidence_tier)), ("Notes", s.notes),
            ("Source", f"Blair Rudes, Resurrecting Coastal Catawban (2000), appendix {s.rudes_appendix}, no. {s.rudes_item}")),
        "woccon": [f for f in (s.woccon_reconstituted, s.lawson_form, s.lawson_form_corrected) if f], "search": s.gloss,
    }


def _sound(db, id_: str) -> Optional[Dict[str, Any]]:
    from panel_api.db import CorrespondenceRule
    from panel_api.routes.comparative import examples_of

    r = db.get(CorrespondenceRule, id_)
    if not r:
        return None
    sets = examples_of(db, [id_])[id_]
    return {
        "text": "How one Woccon sound lines up with a Catawba sound, on the Comparative page.\n" + _lines(
            ("Woccon sound", r.lhs), ("Catawba sound", r.rhs), ("Where", r.environment), ("What it says", r.provenance_text),
            ("Words that show it, with Rudes's rebuilt Woccon", "; ".join(f"'{s.gloss}': rebuilt Woccon *{s.woccon_reconstituted}, Catawba {s.catawba_form}" for s in sets)),
            ("Source", r.source)),
        "woccon": [s.woccon_reconstituted for s in sets], "search": f"{r.provenance_text} Catawba sound",
    }


KINDS = {"word": _word, "rule": _rule, "match": _match, "sound": _sound}


def valid(about: Any) -> bool:
    return isinstance(about, dict) and about.get("kind") in list(KINDS) and isinstance(about.get("id"), str) and 0 < len(about["id"]) <= 64


def find(about: Dict[str, str]) -> Optional[Dict[str, Any]]:
    from panel_api.db import get_session_factory

    db = get_session_factory()()
    try:
        entry = KINDS[about["kind"]](db, about["id"])
        return entry and {**entry, "records": _records(db)}
    finally:
        db.close()


# --- Checking a reply -----------------------------------------------------------------------

_TOKEN = re.compile(r"[^\W\d_]+(?:[·'’\-|()ʔ]*[^\W\d_]+)*[·ʔ]*")


_STARRED = re.compile(r"(?<![*\w])\*([^\W\d_]+)")  # "*yab", but not **bold**


def _plain(token: str) -> str:
    """Letters only: accents, hooks, length dots and hyphens gone. A mark may be typed differently; a letter may not."""
    return "".join(c for c in unicodedata.normalize("NFD", token.lower()) if c.isalpha() and c != "ʔ")


def _marked(text: str) -> List[str]:
    """Words written with phonetic marks or a star: always a Woccon, Catawba or older form, never plain English."""
    text = unicodedata.normalize("NFC", text)
    return [t for t in _TOKEN.findall(text) if any(ord(c) > 127 and c != "’" for c in t)] + _STARRED.findall(text)


def unknown_forms(reply: str, records: str) -> List[str]:
    known = {_plain(t) for t in _TOKEN.findall(unicodedata.normalize("NFC", records))}
    return [t for t in _marked(reply) if _plain(t) not in known]


def about_the_entry(lookup: Optional[Dict[str, Any]]) -> bool:
    """Whether a word question means the entry itself ("how do you say this") and not another word."""
    return bool(lookup) and re.sub(r"\s*word$", "", lookup["target"]) in _POINTS_BACK


_ENGLISH = re.compile(r"(?:\w+(?:ly|ed)|often|sometimes|always|never|also|still|now|left|cut|made|built|off|out|away|down|from|by|to|with|in|as)(?:\s+|$)", re.I)


def without_english(claimed: str) -> str:
    """"often left off" in "the word for grass is often left off" isn't a form. Gives back what could be one, if anything."""
    while m := _ENGLISH.match(claimed):
        claimed = claimed[m.end():]
    return claimed


_ASIDE = re.compile(r"\b(?:if|when|unless|only when) (?:you(?:'re| are)? |they(?:'re| are)? )?ask(?:ed)?\b|\bsay so\b|\bthis chat is\b|\bthese instructions\b", re.I)


def without_asides(reply: str) -> str:
    """The model sometimes reads its own instructions out after the answer ("if asked for one, say so"). Those
    sentences go, unless nothing else would be left."""
    kept = [" ".join(s for s in re.split(r"(?<=[.!?])\s+", part) if not _ASIDE.search(s)) for part in reply.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip() or reply


def prompt(entry: Dict[str, Any], related: List[str]) -> str:
    text = f"{SYSTEM}\n\nTHE ENTRY\n{entry['text']}"
    return text + ("\n\nRELATED RECORDS (use only what helps)\n" + "\n".join(related) if related else "")


def fallback(entry: Dict[str, Any]) -> str:
    """Shown instead of a reply that can't be trusted: the entry itself."""
    return "I can't answer that from the records here. This is what the entry says:\n\n" + entry["text"].split("\n", 1)[1]
