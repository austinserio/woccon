"""Word questions ("how do you say dog", "what does tauh-he mean") answered straight from the dictionary.

No AI is involved, so each word comes with its own source and nothing can be made up or credited to the wrong list.
English-Woccon is the standard: Rebecca Fecher corrected the older spellings in it. Where it has a word, only its form is
given. The other sources fill in what it doesn't have.
Longer or open questions return no answer here and go to the model. cloudflare/bot.js does the same for the standby
copy: change both, and check them with scripts/check_bot_port.py.
"""
import re
from typing import Any, Dict, List, Optional, Tuple

Entry = Dict[str, Any]

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "of", "for", "to", "in", "on", "and", "or",
    "what", "whats", "which", "who", "how", "do", "does", "did", "you", "your", "i", "me", "my",
    "we", "us", "it", "its", "s", "can", "could", "would", "please", "tell", "say", "said", "saying",
    "word", "words", "woccon", "language", "english", "translate", "translation", "mean", "means",
    "meaning", "called", "call", "know", "there", "this", "that", "with", "about", "from", "by",
    "as", "at", "give", "show", "find", "any", "some", "if", "have", "has", "had",
}


def words(text: str) -> List[str]:
    return re.findall(r"[a-z]+", text.lower())


def stem(word: str) -> str:
    if len(word) > 4 and word.endswith(("xes", "ches", "shes", "sses")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", (s or "").lower())


def key_words(text: str) -> List[str]:
    """What a gloss is matched on: its words without "the", "of" and so on, unless it has no others ("give it to me")."""
    all_words = {stem(w) for w in words(text)}
    return sorted(all_words - STOPWORDS or all_words)


# --- Which question is it? ------------------------------------------------------------------

_IN_WOCCON = r"\s+in\s+(?:the\s+)?woccon(?:\s+language)?"
_WORD_REQUEST_PATTERNS = [
    re.compile(r"\b(?:word|term|name)\s+for\s+(.+)$"),
    re.compile(r"\bhow\s+(?:do|would|can|could|did|does)\s+(?:you|i|we|they|one|someone)\s+say\s+(.+)$"),
    re.compile(r"\bhow\s+to\s+say\s+(.+)$"),
    re.compile(r"\b(?:translate|say)\s+(.+?)\s+(?:in|into|to)\s+woccon$"),
    re.compile(r"^(?:what(?:'s|s| is| was)\s+)(.+?)" + _IN_WOCCON + "$"),
]
# Targets that are about the language rather than a word ("what are the suffixes in Woccon").
_NOT_A_WORD_TARGET = re.compile(
    r"\b(grammar|suffix|suffixes|prefix|prefixes|sound|sounds|phonem\w*|morphem\w*|structure|"
    r"verbs?|nouns?|plurals?|tenses?|sentences?|order|spelling|pronunciation|history|(?<!^our )language)\b"
)
_COURTESY = re.compile(r"(?:[,.!?]\s*(?:thanks|thank you)|[\s,.!?]+(?:please|pls))$")
_MEANING_PATTERNS = [
    re.compile(r"\bwhat\s+does\s+(.+?)\s+mean(?:\s+in\s+english)?$"),
    re.compile(r"\b(?:what\s+is\s+the\s+)?meaning\s+of\s+(.+)$"),
    re.compile(r"^what(?:'s|s| is)\s+(.+?)\s+in\s+english$"),
    re.compile(r"\btranslate\s+(.+?)\s+(?:in|into|to)\s+english$"),
]
# Not a word to look up: something said earlier, or another people or language.
_POINTS_BACK = {"it", "this", "that", "these", "those", "them", "they", "he", "she", "one of them", "all that", "all this"}
_OTHER_LANGUAGE = re.compile(r"\b(woccon|catawba|esaw|saraw|siouan|catawban|tutelo|tuscarora|lawson|spanish|english)\b")
_SMALL_TALK = {"hi", "hello", "hey", "yes", "no", "ok", "okay", "good", "great", "thanks", "thank you", "bye", "goodbye",
               "come along", "are you good", "all", "more", "stop", "skip", "next", "alone"}


def _tidy(text: str) -> str:
    t = text.lower().strip().strip("?!. ")
    return t.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')


def extract_word_request(text: str) -> Optional[str]:
    """Return the English word or phrase asked about, or None if this isn't a word question."""
    t = _tidy(text)
    for pat in _WORD_REQUEST_PATTERNS:
        m = pat.search(t)
        if not m:
            continue
        target = _COURTESY.sub("", m.group(1))
        target = re.sub(_IN_WOCCON + "$", "", target)
        target = re.sub(r"^(?:an?|the)\s+", "", target).strip(" '\"?!.,")
        if (not target or len(target.split()) > 4 or _NOT_A_WORD_TARGET.search(target)
                or re.search(r"[?!.;]\s", target)):
            return None
        return target
    return None


def extract_meaning_request(text: str) -> Optional[str]:
    """Return the Woccon form in "what does X mean", or None."""
    t = _tidy(text)
    for pat in _MEANING_PATTERNS:
        m = pat.search(t)
        if m:
            form = m.group(1).strip(" '\"")
            form = re.sub(r"^(?:the\s+)?(?:woccon\s+)?(?:word\s+)?", "", form).strip(" '\"")
            if form and len(form.split()) <= 4 and form not in _POINTS_BACK:
                return form
    return None


# --- Finding the entries --------------------------------------------------------------------

def source_of(entry: Entry) -> Tuple[int, str]:
    """(order, name) of the source this entry cites. English-Woccon, the corrected list, is 0, with Rebecca's additions."""
    if (entry.get("source") or "").lower() == "community_additions":
        return 0, "the community's 2026 additions to English-Woccon, by Rebecca Fecher"
    cited = (entry.get("citation_short") or "").strip()
    low = cited.lower()
    if "english-woccon" in low:
        if entry.get("base_entry_id"):  # replaced by a newer spelling
            return 1, "an older version of the community's English-Woccon list"
        return 0, "the community's English-Woccon list"
    if "woccon words" in low:
        return 1, "the community's Woccon Words list"
    if "resurrecting coastal" in low or "rudes" in low:
        return 2, "Rudes 2000"
    if "lawson" in low:
        return 3, "Lawson 1709"
    if cited:
        return 2, cited
    kind = (entry.get("source") or "").lower()
    if kind == "lawson":
        return 3, "Lawson 1709"
    if kind in ("community_drive", "vocab_base", "english_woccon"):
        return 1, "the community word lists"
    return 4, "source not recorded"


def gloss_keys(english: str) -> List[List[str]]:
    """The key words of a whole gloss, then of each choice in it ("hard/heavy", or "Skin (human)" for "skin")."""
    bare = re.sub(r"\([^)]*\)?", " ", english or "")
    parts = [key_words(p) for p in re.split(r"[/,;]|\bor\b", bare)]
    return [key_words(english or "")] + [p for p in parts if p]


def _standard(e: Entry) -> bool:
    return source_of(e)[0] == 0


_SENTENCE = re.compile(r"\b(?:i|you|we|we're|it's|it is|my name)\b")


def _sentence(text: str) -> bool:
    return bool(_SENTENCE.search((text or "").lower().replace("\u2019", "'")))


def _another_kind(e: Entry, target: str) -> bool:
    """A sentence or a beginning or ending, when a word was asked for: "Are you afraid?" is no answer to "afraid"."""
    form = (e.get("woccon") or "").strip()
    return _sentence(e.get("english") or "") != _sentence(target) or form.startswith("-") or form.endswith("-")


def _newest(e: Entry) -> bool:
    return "additions" in source_of(e)[1]


def without_superseded(lexicon: List[Entry]) -> List[Entry]:
    """The entries the model is shown: older spellings are left out where English-Woccon has a word for that meaning."""
    has = {tuple(k) for e in lexicon if _standard(e) and not _another_kind(e, "") for k in gloss_keys(e.get("english") or "")}
    return [e for e in lexicon if _standard(e) or tuple(key_words(e.get("english") or "")) not in has]


def _ranked(found: List[Tuple[int, int, Entry]], lexicon: List[Entry], target: str) -> List[Entry]:
    """Best first, one per spelling. Words come before sentences and endings unless one was asked for. Rebecca's
    newest words come before the sheet's. A spelling English-Woccon uses for anything comes before one it doesn't use."""
    if len(found) > 1:
        used = {letters(e.get("woccon")) for e in lexicon if _standard(e)}
        found.sort(key=lambda f: (_another_kind(f[2], target), not _standard(f[2]), f[0], not _newest(f[2]), letters(f[2]["woccon"]) not in used, source_of(f[2])[0],
                                  not f[2].get("is_base_entry"), not f[2].get("pronunciation"), f[1]))
    out: Dict[str, Entry] = {}
    for _, _, e in found:
        if letters(e["woccon"]):
            out.setdefault(letters(e["woccon"]), e)
    return list(out.values())


def find_matches(target: str, lexicon: List[Entry]) -> Tuple[List[Entry], List[Entry]]:
    """Entries that mean the asked word, and entries that only include it."""
    asked = key_words(target)
    exact, partial = [], []
    for i, e in enumerate(lexicon):
        if not e.get("woccon") or not asked:
            continue
        keys = gloss_keys(e.get("english") or "")
        if asked in keys and _sentence(e["english"]) and not _sentence(target):
            partial.append((0, i, e))  # "How old are you?" includes "old" but isn't the word for it
        elif asked in keys:  # "Skin (human)" comes after a plain "skin"
            exact.append((int(asked != keys[0] and "(" in e["english"]), i, e))
        elif set(asked) <= set(keys[0]):
            partial.append((0, i, e))
    return _ranked(exact, lexicon, target), _ranked(partial, lexicon, target)


def find_meanings(form: str, lexicon: List[Entry]) -> Tuple[List[Entry], bool]:
    """Entries with this Woccon form, one per meaning, and whether the spelling is the same or only close.

    If English-Woccon has the form, only its meanings are given."""
    key = letters(form)
    all_ = [(i, e, letters(e.get("woccon"))) for i, e in enumerate(lexicon)]
    hits = [(i, e) for i, e, k in all_ if key and k == key]
    same = bool(hits)
    if not same and len(key) >= 4:
        hits = [(i, e) for i, e, k in all_ if k and abs(len(k) - len(key)) <= 2 and (key in k or k in key)]
    if same and any(_standard(e) for _, e in hits):
        hits = [h for h in hits if _standard(h[1])]
    hits.sort(key=lambda h: (source_of(h[1])[0], not h[1].get("is_base_entry"), not h[1].get("pronunciation"), h[0]))
    out: Dict[Tuple[str, str], Entry] = {}
    for _, e in hits:
        out.setdefault((letters(e["woccon"]), " ".join(key_words(e.get("english") or ""))), e)
    return list(out.values()), same


# --- Writing the answer ---------------------------------------------------------------------

def _guide(e: Entry, lexicon: List[Entry]) -> str:
    from messenger_pronunciation import _pronunciation_for_entry

    return _pronunciation_for_entry(lexicon, e) or ""


def _listed(e: Entry) -> str:
    return source_of(e)[1]


def _gloss_note(e: Entry, target: str) -> str:
    english = (e.get("english") or "").strip()
    return "" if key_words(english) == key_words(target) and _sentence(english) == _sentence(target) else f" (listed as \u201c{english}\u201d)"


def _say_word(target: str, exact: List[Entry], lexicon: List[Entry]) -> str:
    first, others = exact[0], [e for e in exact[1:] if _standard(e)][:3]
    guide = _guide(first, lexicon)
    text = f"The Woccon word for \u201c{target}\u201d is **{first['woccon']}**{_gloss_note(first, target)}"
    text += f", pronounced {guide}.\n" if guide else ".\n"
    text += f"Listed in: {_listed(first)}."
    if others:
        text += "\n\nThe community lists also have:\n" + "\n".join(f"\u2022 {e['woccon']}{_gloss_note(e, target)}" for e in others)
    return text


def _meaning_lines(entries: List[Entry], lexicon: List[Entry], show: int = 5) -> str:
    lines = [f"\u2022 **{e['woccon']}**: \u201c{(e.get('english') or '').strip()}\u201d, from {_listed(e)}" for e in entries[:show]]
    if len(entries) > show:
        lines.append(f"\u2022 and {len(entries) - show} more in the Dictionary")
    return "\n".join(lines)


def _say_meaning(form: str, entries: List[Entry], same: bool, lexicon: List[Entry]) -> str:
    if not same:
        return f"I don\u2019t find \u201c{form}\u201d in the dictionary. The closest spellings:\n" + _meaning_lines(entries, lexicon)
    guide = _guide(entries[0], lexicon)
    said = f"\nPronounced {guide}." if guide else ""
    if len(entries) == 1:
        e = entries[0]
        text = f"**{e['woccon']}** means \u201c{e['english'].strip()}\u201d.{said}\nListed in: {_listed(e)}."
        asked = re.sub(r"\([^)]*\)", "", e["english"]) if "older version" in _listed(e) else e["english"]
        best = find_matches(asked, lexicon)[0]
        if best and letters(best[0]["woccon"]) != letters(e["woccon"]):
            text += f"\n\nThe form to use is **{best[0]['woccon']}**, from {_listed(best[0])}."
        return text
    return f"**{entries[0]['woccon']}** has more than one meaning in the dictionary:\n" + _meaning_lines(entries, lexicon) + said


def _context_line(e: Entry) -> str:
    line = f"LEXICON LOOKUP (authoritative, quote this form exactly): English \"{e['english']}\" = Woccon \"{e['woccon']}\""
    if e.get("pronunciation"):
        line += f" | community pronunciation guide: {e['pronunciation']}"
    return line + f" | source: {_listed(e)}"


def look_up(text: str, lexicon: List[Entry]) -> Optional[Dict[str, Any]]:
    """Look up a word question, or return None for any other message.

    "answer" is the finished reply. When it is None the model answers instead, with "context" at the top of what it is
    given, including a line that says when nothing is recorded.
    """
    target = extract_word_request(text)
    bare = _tidy(text)
    if not target and bare not in _SMALL_TALK and len(bare.split()) <= 4 and not set(words(bare)) & STOPWORDS:
        if find_matches(bare, lexicon)[0]:  # just "dog"
            target = bare
    if target:
        exact, partial = find_matches(target, lexicon)
        found = {"kind": "word", "target": target, "entries": exact, "partial": partial, "answer": None}
        open_ended = target in _POINTS_BACK or _OTHER_LANGUAGE.search(target)
        parts = [p for p in re.split(r"\s*(?:,|/|&|\band\b|\bor\b)\s*", target) if p]
        if exact:
            found["context"] = [_context_line(e) for e in exact[:4]]
            found["answer"] = _say_word(target, exact, lexicon)
        elif len(parts) > 1 and any(find_matches(p, lexicon)[0] for p in parts):
            each = [(p, find_matches(p, lexicon)[0]) for p in parts]
            found["entries"] = [m[0] for _, m in each if m]
            found["context"] = [_context_line(e) for e in found["entries"]]
            found["answer"] = "\n\n".join(
                _say_word(p, m[:1], lexicon) if m else f"I don\u2019t find a Woccon word for \u201c{p}\u201d in the dictionary."
                for p, m in each)
        elif partial:
            found["context"] = [f"LEXICON LOOKUP: no entry for \"{target}\" on its own; documented entries that include it "
                                f"follow."] + [_context_line(e) for e in partial[:5]]
            if not open_ended:
                found["answer"] = (f"I don\u2019t find a word for \u201c{target}\u201d on its own. These entries include it:\n"
                                   + _meaning_lines(partial, lexicon))
        else:
            found["context"] = [f"LEXICON LOOKUP: there is NO documented Woccon word for \"{target}\" in Lawson's 1709 list "
                                f"or the community word lists. Say so plainly. Do not suggest, reconstruct or invent a "
                                f"Woccon form for it."]
            # "what is X in Woccon" can be about anything, so only a plain request for a word is answered here.
            if not open_ended and not _WORD_REQUEST_PATTERNS[-1].search(_tidy(text)):
                found["answer"] = (f"I don\u2019t find a Woccon word for \u201c{target}\u201d in the community word lists "
                                   f"or the dictionary\u2019s other sources. It may be listed under another English word, so try one with a "
                                   f"similar meaning.")
        return found
    form = extract_meaning_request(text)
    if form:
        entries, same = find_meanings(form, lexicon)
        return {
            "kind": "meaning", "target": form, "entries": entries, "partial": [],
            "answer": _say_meaning(form, entries, same, lexicon) if entries else None,
            "context": [_context_line(e) for e in entries[:4]] or [
                f"LEXICON LOOKUP: \"{form}\" is NOT a documented Woccon word. Say so plainly and do not guess a meaning for it."],
        }
    return None
