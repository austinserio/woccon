"""Rebecca Fecher's additions to English-Woccon: into the dictionary after every vocabulary sync.

The words are in woccon_language/community_additions.json. They are the community's own forms, credited to Rebecca and never
to Lawson. Where the English-Woccon sheet already has the same form and meaning, its row stands and nothing is added.
"""
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from panel_api.db import CanonicalLexicon, SourceDocument
from panel_api.services.pronunciation import normalize_pronunciation
from panel_api.services.lexicon_classifier import apply_lexicon_classification
from panel_api.services.vocab_match import fuzzy_woccon_key, normalize_woccon

log = logging.getLogger("community_additions")

ADDITIONS = Path(__file__).resolve().parents[2] / "woccon_language" / "community_additions.json"
SOURCE = "community_additions"
METHOD = "community_addition"
TITLE = "Additions to English-Woccon, December 2026"


def load_additions() -> List[Dict[str, Any]]:
    # Held back from the public copy of the code, so it may not be there.
    return json.loads(ADDITIONS.read_text(encoding="utf-8"))["entries"] if ADDITIONS.is_file() else []


def additions_document(db: Session, *, create: bool = False) -> Optional[SourceDocument]:
    doc = db.query(SourceDocument).filter(SourceDocument.source_type == SOURCE).first()
    if doc is None and create:
        doc = SourceDocument(
            title=TITLE,
            short_title=TITLE,
            source_type=SOURCE,
            status="ready",
            authors=json.dumps(["Fecher, Rebecca"]),
            year="2026",
            citation_text="Fecher, Rebecca. 2026. Additions to English-Woccon: new words, endings and phrases made by the "
                          "community, received December 30, 2026.",
        )
        db.add(doc)
        db.flush()
    return doc


def _gloss(english: Optional[str]) -> str:
    bare = re.sub(r"[^a-z]+", " ", (english or "").lower()).strip()
    return re.sub(r"^(?:an?|the) ", "", bare)


def _form(woccon: str) -> tuple:
    """Letters, and which side a beginning or ending attaches to, so "-te" is never taken for a word "te"."""
    w = normalize_woccon(woccon)
    return fuzzy_woccon_key(w), w.startswith("-"), w.endswith("-")


def apply_community_additions(db: Session) -> Dict[str, int]:
    """Add what is missing and link the older spellings under the newer ones. Safe to run again."""
    stats = {"entries": 0, "already_listed": 0, "created": 0, "kept": 0, "older_spellings_linked": 0, "guides_set": 0}
    entries = load_additions()
    if not entries:
        return stats
    doc = additions_document(db, create=True)
    sheets = {d.id for d in db.query(SourceDocument).filter(SourceDocument.source_type == "pronunciation_guide")}
    rows = db.query(CanonicalLexicon).all()
    for i, e in enumerate(entries):
        stats["entries"] += 1
        woccon, english = e["woccon"], e["english"]
        same = [r for r in rows if _form(r.woccon) == _form(woccon) and _gloss(r.english) == _gloss(english)]
        sheet = next((r for r in same if r.is_base_entry and r.source != SOURCE
                      and (r.source_document_id in sheets or r.source == "english_woccon")), None)
        ours = next((r for r in same if r.source == SOURCE), None)
        if sheet is not None:
            stats["already_listed"] += 1
            if ours is not None:  # the sheet has caught up
                for r in rows:
                    if r.base_entry_id == ours.id:
                        r.base_entry_id = sheet.id
                db.delete(ours)
                rows.remove(ours)
            head = sheet
        elif ours is not None:
            stats["kept"] += 1
            head = ours
        else:
            head = CanonicalLexicon(source=SOURCE, pos=e["pos"], sort_order=200000 + i)
            stats["created"] += 1
        if head is not sheet:
            head.woccon, head.english, head.woccon_normalized = woccon, english, normalize_woccon(woccon)
            head.source_document_id = doc.id
            head.source_excerpt = f"{english}= {woccon}"
            head.is_base_entry, head.base_entry_id = True, None
            head.base_match_score = head.base_match_method = None
            if ours is None:
                apply_lexicon_classification(head, woccon, english, head.pos, SOURCE)
                db.add(head)
                rows.append(head)
            db.flush()
        if not normalize_pronunciation(head.pronunciation):  # one a person has typed in the portal stands
            same_word = (normalize_pronunciation(r.pronunciation) for r in rows if r is not head and _form(r.woccon) == _form(woccon))
            guide = e.get("guide") or next((g for g in same_word if g), None)
            stats["guides_set"] += head.pronunciation != guide
            head.pronunciation = guide
        if not e.get("replaces"):
            continue
        words = set(_gloss(english).split())
        for r in rows:
            if r is head or r.source == SOURCE or _form(r.woccon) != _form(e["replaces"]) or not words <= set(_gloss(r.english).split()):
                continue
            for v in rows:
                if v.base_entry_id == r.id and v is not head:
                    v.base_entry_id = head.id
            r.is_base_entry, r.base_entry_id = False, head.id
            r.base_match_score, r.base_match_method = 1.0, METHOD
            stats["older_spellings_linked"] += 1
    # The same word with another meaning is said the same way: Mo "yes" and mo "good".
    guides = {_form(e["woccon"]): e["guide"] for e in entries if e.get("guide")}
    for r in rows:
        if r.is_base_entry and (r.source == "english_woccon" or r.source_document_id in sheets) and not normalize_pronunciation(r.pronunciation):
            guide = guides.get(_form(r.woccon))
            stats["guides_set"] += bool(guide)
            r.pronunciation = guide
    db.commit()
    log.info("Community additions: %s", stats)
    return stats
