"""Decisions on the waiting Catawba words: which screen a word belongs on, and what an answer does to it.

  skim    one spelling to look at beside the print: the readings agree, or differ only in capitals, spaces or punctuation,
          or a recheck of the page found the word just as it was typed, with its meaning
  choice  the readings differ, a mark was unclear, the word wasn't found, or someone said "wrong" on the skim
  unsure  someone looked and couldn't tell

An answer is a row in catawba_answers and a change to the word's own row. Nothing is written to the staging files here:
see CatawbaAnswer in panel_api/db.py.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

from panel_api.db import CanonicalLexicon, CatawbaAnswer, PendingCatawbaLexicon, SourceDocument, User

WAITING = ("pending", "modified")
FIRST = Path(__file__).resolve().parents[2] / "woccon_language" / "catawba_review_first.json"   # made by scripts/review_first.py
SETTLED = ("match", "form", "edit", "not_catawba", "rejected", "duplicate")
KEPT = ("catawba", "english", "status", "verification_status", "catawba_prev", "reviewer_notes")


def nfc(s: Optional[str]) -> str:
    return unicodedata.normalize("NFC", (s or "").strip())


def loose(s: str) -> str:
    """A spelling without what never matters here: capitals, spaces and sentence punctuation. Marks stay."""
    return re.sub(r"[\s.,;:!?\-–—\"“”()\[\]/]+", "", nfc(s).replace("’", "'").replace("‘", "'")).casefold()


def location(row) -> Dict:
    try:
        return json.loads(row.source_image) if row.source_image else {}
    except ValueError:
        return {}


def spellings(row, loc: Dict, rivals: Iterable = ()) -> List[str]:
    """Every way the word has been read, the stored one first."""
    forms = [row.catawba, *(v.get("form") for v in loc.get("variants") or []), loc.get("suggested"),
             *(rechecked(loc).get("also") or []), *(r.catawba for r in rivals)]
    return list(dict.fromkeys(nfc(f) for f in forms if f and f.strip()))


def rechecked(loc: Dict) -> Dict:
    """What a later look at the printed page found for a doubtful word (scripts/apply_recheck.py). Empty if it had none."""
    return loc.get("recheck") or {}


def other_readings(row, loc: Dict, rivals: Iterable = ()) -> List[str]:
    """Readings that differ from the stored spelling, older and set-aside ones too: they show which letters were in doubt."""
    forms = [*spellings(row, loc, rivals), row.catawba_prev, *(loc.get("read_also") or [])]
    return list({loose(f): nfc(f) for f in forms if f and loose(f) not in ("", loose(row.catawba))}.values())


def shuffled(entry_id: str, forms: List[str]) -> List[str]:
    """A fixed order that doesn't follow who read what, so position gives nothing away (page_reread/review_page.py)."""
    return sorted(forms, key=lambda f: hashlib.sha256(f"{entry_id}|{f}".encode()).hexdigest())


def spot(row, loc: Dict):
    """Where the word is printed, the same for every entry read from the same ink."""
    return (row.source_document_id, loc.get("page"), *(round(float(v), 3) for v in loc["word"])) if loc.get("word") else None


def gloss_words(english: Optional[str]) -> set:
    return set(re.findall(r"[a-z]+", (english or "").lower())) - {"to", "a", "an", "the", "of", "it", "is", "was", "or", "and"}


def same_print(db: Session, document_id: Optional[str] = None) -> Dict:
    """Entries by the spot they were read from: two spellings of one printed word can't both be right."""
    q = db.query(PendingCatawbaLexicon).filter(PendingCatawbaLexicon.status != "rejected")
    if document_id:
        q = q.filter(PendingCatawbaLexicon.source_document_id == document_id)
    out: Dict = {}
    for row in q:
        out.setdefault(spot(row, location(row)), []).append(row)
    out.pop(None, None)
    return out


def rivals_of(row, loc: Dict, spots: Dict) -> list:
    """Other entries for the same printed word with the same meaning."""
    return [r for r in spots.get(spot(row, loc), []) if r.id != row.id and gloss_words(r.english) & gloss_words(row.english)]


def english_words(db: Session) -> set:
    """Every word used in a meaning."""
    return {w for (e,) in db.query(PendingCatawbaLexicon.english) for w in re.findall("[a-z]{3,}", (e or "").lower())}


def looks_english(row, english: set) -> bool:
    """Interlinear sources print an English line under the Catawba one, and some of it was taken for Catawba
    ("man", "daughter-his"). A person decides; it must never be waved through because the letters match."""
    if not (row.catawba or "").isascii():
        return False
    parts = re.findall("[a-z]+", row.catawba.lower())
    long = [w for w in parts if len(w) > 2]
    meaning = re.findall("[a-z]+", (row.english or "").lower())
    return bool(parts) and (parts == meaning or any(len(w) > 1 and w in meaning for w in parts)
                            or sum(w in english for w in long) * 2 > len(long))


def queue_of(row, loc: Dict, last: Optional[CatawbaAnswer], rivals: Iterable = (), english: bool = False) -> str:
    if last and last.verdict == "unsure":
        return "unsure"
    if last and last.verdict == "wrong":
        return "choice"
    status = row.verification_status or ""
    found = rechecked(loc).get("means") == "yes"  # the page has it with this meaning: only the spelling is left to look at
    if (status.startswith("needs_review") and not found) or status == "not_a_catawba_word" or english:
        return "choice"
    return "skim" if len({loose(f) for f in spellings(row, loc, rivals)}) == 1 else "choice"


def last_answers(db: Session, entry_ids: Optional[List[str]] = None) -> Dict[str, CatawbaAnswer]:
    q = db.query(CatawbaAnswer).filter(CatawbaAnswer.undone_at.is_(None))
    if entry_ids is not None:
        q = q.filter(CatawbaAnswer.entry_id.in_(entry_ids))
    return {a.entry_id: a for a in q.order_by(CatawbaAnswer.created_at)}


def meanings(english: Optional[str]) -> set:
    parts = re.split(r"[/,;()\[\]]| or ", (english or "").lower())
    return {re.sub(r"^(to|a|an|the|my|his|her|your) ", "", re.sub(r"[^a-z ]", "", p).strip()) for p in parts} - {""}


def woccon_meanings(db: Session) -> set:
    return set().union(*(meanings(e) for e, in db.query(CanonicalLexicon.english)), set())


def first_places() -> Dict:
    """Where each word stands on the list of those that matter most for Woccon; empty if the list is missing."""
    words = json.loads(FIRST.read_text(encoding="utf-8"))["words"] if FIRST.exists() else []
    return {(nfc(w["catawba"]), w["english"]): n for n, w in enumerate(words)}


def waiting(db: Session) -> List[Dict]:
    """Every waiting word with its screen. The listed words that matter most for Woccon come first, then the others that share a meaning
    with a Woccon word, then page order, so that one printer's marks are read together."""
    first = first_places()
    known, last, spots, vocabulary = woccon_meanings(db), last_answers(db), same_print(db), english_words(db)
    docs = {d.id: d for d in db.query(SourceDocument).filter(SourceDocument.content_language == "catawba")}
    out = []
    for row in db.query(PendingCatawbaLexicon).filter(PendingCatawbaLexicon.status.in_(WAITING)):
        loc, doc = location(row), docs.get(row.source_document_id)
        rivals, english = rivals_of(row, loc, spots), looks_english(row, vocabulary)
        out.append({"row": row, "loc": loc, "doc": doc, "last": last.get(row.id), "rivals": rivals, "english": english,
                    "queue": queue_of(row, loc, last.get(row.id), rivals, english),
                    "useful": bool(meanings(row.english) & known)})
    place = lambda x: (x["loc"].get("word") or [0, x["loc"].get("y0") or 0])[1::-1]
    out.sort(key=lambda x: (first.get((nfc(x["row"].catawba), x["row"].english), len(first)), not x["useful"], x["doc"].title if x["doc"] else "", x["loc"].get("page") or x["row"].source_page or 0,
                            *place(x), x["row"].id))
    return out


def record(db: Session, row: PendingCatawbaLexicon, user: User, verdict: str, *, catawba: Optional[str] = None,
           english: Optional[str] = None, options: Optional[List[str]] = None, note: str = "") -> CatawbaAnswer:
    """Save one answer and apply it to the word."""
    before = {k: getattr(row, k) for k in KEPT} | {"source_image": location(row), "source_page": row.source_page}
    catawba, english = nfc(catawba) or row.catawba, nfc(english) or row.english
    answer = CatawbaAnswer(entry_id=row.id, source_document_id=row.source_document_id, user_id=user.id, verdict=verdict,
                           before_json=json.dumps(before, ensure_ascii=False), catawba=catawba, english=english,
                           options_json=json.dumps(options, ensure_ascii=False) if options else None, note=note.strip())
    db.add(answer)
    if verdict in ("form", "edit") and (catawba, english) != (row.catawba, row.english):
        if catawba != row.catawba:
            row.catawba_prev = row.catawba_prev or row.catawba
        row.catawba, row.english = catawba, english
    if verdict in ("match", "form"):
        row.status, row.verification_status = "approved", "reviewed"
    elif verdict == "edit":
        row.verification_status = "reviewed"
    elif verdict in ("not_catawba", "rejected", "duplicate"):
        row.status = "rejected"
        if verdict == "not_catawba":
            row.verification_status = "not_a_catawba_word"
    return answer


def settle(db: Session, row: PendingCatawbaLexicon, user: User, catawba: str, english: str, *, options: List[str], note: str) -> List[CatawbaAnswer]:
    """Save the spelling a person chose. One printed word leaves one entry: waiting copies of it are set aside, and if an
    approved entry already has this spelling and meaning, this one is the copy."""
    rivals = rivals_of(row, location(row), same_print(db, row.source_document_id))
    same = (nfc(catawba), nfc(english) or row.english)
    if any(r.status == "approved" and (nfc(r.catawba), r.english) == same for r in rivals):
        return [record(db, row, user, "duplicate", options=options, note=note or f"Already approved as {same[0]}.")]
    done = [record(db, row, user, "form", catawba=catawba, english=english, options=options, note=note)]
    for r in rivals:
        if r.status in WAITING:
            done.append(record(db, r, user, "duplicate", note=f"The same printed word as {same[0]}, “{same[1]}”."))
    return done


def undo(db: Session, answer: CatawbaAnswer) -> bool:
    """Put the word back as it was. Refused if anything has happened to it since."""
    row = db.get(PendingCatawbaLexicon, answer.entry_id)
    last = last_answers(db, [answer.entry_id]).get(answer.entry_id)
    if not row or not last or last.id != answer.id or answer.undone_at:
        return False
    if answer.verdict in ("match", "form", "not_catawba", "rejected", "duplicate") and row.status not in ("approved", "rejected"):
        return False
    if answer.verdict in ("match", "form") and (row.catawba, row.english) != (answer.catawba, answer.english):
        return False
    before = json.loads(answer.before_json)
    for k in KEPT:
        setattr(row, k, before.get(k))
    answer.undone_at = datetime.now(timezone.utc)
    return True


def settled_keys(db: Session, document_id: str) -> set:
    """The spellings and meanings people have already dealt with in a source, as the staging file has them."""
    q = db.query(CatawbaAnswer.before_json).filter(CatawbaAnswer.source_document_id == document_id,
                                                  CatawbaAnswer.undone_at.is_(None), CatawbaAnswer.verdict.in_(SETTLED))
    return {tuple(b[k].strip().lower() for k in ("catawba", "english")) for b in (json.loads(j) for j, in q)}
