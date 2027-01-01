"""Find a word whether or not the special marks are typed: 'namaya' finds nᴀmá·yaʔ, and so does the form itself.

Marks, length dots, glottal stops and spaces don't count. ə answers to a, e or u; č to c, ch or tc; š to s or sh.
Someone who does type marks gets the exact matches, and the unmarked ones only when there are none.
"""
from __future__ import annotations

import functools
import re
import unicodedata

from sqlalchemy import case, func, or_

SAME = str.maketrans({"ᴀ": "a", "ʌ": "a", "ǝ": "ə", "ɔ": "o", "ɛ": "e", "ı": "i", "ɪ": "i", "ʊ": "u", "ŋ": "n", "č": "c", "š": "s"})
TYPED = {"a": "[aə]", "e": "[eə]", "u": "[uə]", "ə": "[əaeu]"}


@functools.lru_cache(maxsize=60000)
def plain(text: str) -> str:
    s = unicodedata.normalize("NFC", (text or "").lower()).replace("tš", "c").translate(SAME)
    s = "".join(c for c in unicodedata.normalize("NFD", s) if "a" <= c <= "z" or c == "ə")
    return re.sub("tc|ch", "c", s).replace("sh", "s")


def search(query, model, q: str, forms: tuple, english):
    """(query narrowed to what matches q, the order: the whole word or meaning, then matches as typed, then the unmarked ones)."""
    q = unicodedata.normalize("NFC", q.strip())
    typed = or_(*(c.ilike(f"%{q}%") for c in (*forms, english)))
    letters = plain(q)
    marked = any(ord(c) > 127 for c in q)
    if len(letters) < 2 or marked and query.filter(typed).first():
        return query.filter(typed), None
    find, ids, whole = re.compile("".join(TYPED.get(c, c) for c in letters)), [], []
    for i, *found in query.with_entities(model.id, *forms).order_by(None):
        spellings = [plain(f) for f in found if f]
        if any(map(find.search, spellings)):
            ids.append(i)
            if any(map(find.fullmatch, spellings)):
                whole.append(i)
    return query.filter(or_(typed, model.id.in_(ids))), case((or_(func.lower(english) == q.lower(), model.id.in_(whole)), 0), (typed, 1), else_=2)
