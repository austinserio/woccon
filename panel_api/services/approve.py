"""Approving a word or rule puts it straight into the dictionary or the rules."""
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from panel_api.db import CanonicalLexicon, CanonicalRule, PendingLexicon, PendingRule
from panel_api.services.audit import write_audit
from panel_api.services.duplicates import normalize_text
from panel_api.services.vocab_match import find_base_match

LOCATORS = ("source_page", "source_page_end", "source_excerpt", "source_chunk_index", "provenance_status")


def approve_word(db: Session, pending: PendingLexicon, user_id: Optional[str] = None) -> None:
    """Add the word, or update the entry already there. A word in the base vocabulary keeps its entry and gains a variant."""
    key = (pending.woccon or "").strip().lower()
    base_id, score, method = pending.base_entry_id, pending.base_match_score, pending.base_match_method
    if not base_id:
        base_id, score, method = find_base_match(db, pending.woccon, pending.english)

    row = db.query(CanonicalLexicon).filter(CanonicalLexicon.woccon_normalized == key).first()
    in_base = row is not None and row.is_base_entry
    if in_base:
        base_id, method = row.id, method or "woccon_exact"
        row = (
            db.query(CanonicalLexicon)
            .filter(CanonicalLexicon.woccon_normalized == key, CanonicalLexicon.is_base_entry.is_(False), CanonicalLexicon.base_entry_id == base_id)
            .first()
        )
    # Kept in the audit log, because updating an entry writes over what it said.
    before = {"english": row.english, "pos": row.pos, "pronunciation": row.pronunciation, "source_url": row.source_url} if row else None
    if row is None:
        row = CanonicalLexicon(woccon=pending.woccon, woccon_normalized=key, is_base_entry=False, source="community_drive")
        db.add(row)
    elif not in_base:
        row.source = "community_drive"
    for name in ("english", "pos", "pronunciation", *LOCATORS):
        setattr(row, name, getattr(pending, name))
    for name in ("source_url", "source_document_id", "teaching_unit", "word_class", "lesson_band"):
        setattr(row, name, getattr(pending, name) or getattr(row, name))
    if base_id:
        row.base_entry_id, row.base_match_score, row.base_match_method = base_id, score, method
    pending.status = "committed"
    db.flush()  # so the next word approved with it finds this one
    write_audit(db, entity_type="canonical_lexicon", entity_id=row.id, action="approve", user_id=user_id,
                payload={"woccon": row.woccon, "english": row.english, "before": before})


def approve_rule(db: Session, pending: PendingRule, user_id: Optional[str] = None) -> None:
    """Add the rule after the others in its category."""
    last = db.query(func.max(CanonicalRule.sort_order)).filter(CanonicalRule.category == pending.category).scalar()
    row = CanonicalRule(
        sort_order=0 if last is None else last + 1,
        content_normalized=normalize_text(pending.content),
        **{name: getattr(pending, name) for name in ("category", "content", "source_url", "source_document_id", "grammar_domain", "pos_tag", "construction_type", "grammar_lineage", "rule_kind", "correspondence_status", *LOCATORS)},
    )
    db.add(row)
    pending.status = "committed"
    db.flush()
    write_audit(db, entity_type="canonical_rule", entity_id=row.id, action="approve", user_id=user_id,
                payload={"category": row.category, "content": row.content[:200]})
