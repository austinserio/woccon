"""Backfill classification on existing grammar rules."""
import logging
from sqlalchemy.orm import Session

from panel_api.db import CanonicalRule, PendingRule
from panel_api.services.rule_classifier import apply_classification_to_rule

log = logging.getLogger("reclassify")


def reclassify_all_grammar(db: Session, untagged_only: bool = False) -> dict:
    wanted = lambda table: [table.category == "grammar"] + ([table.grammar_domain.is_(None)] if untagged_only else [])
    counts = {"canonical": 0, "pending": 0}
    for row in db.query(CanonicalRule).filter(*wanted(CanonicalRule)).all():
        apply_classification_to_rule(
            row, "grammar", row.content, grammar_lineage=getattr(row, "grammar_lineage", None)
        )
        counts["canonical"] += 1
    for row in db.query(PendingRule).filter(*wanted(PendingRule)).all():
        apply_classification_to_rule(
            row, "grammar", row.content, grammar_lineage=getattr(row, "grammar_lineage", None)
        )
        counts["pending"] += 1
    db.commit()
    log.info("Reclassified grammar rules: %s", counts)
    return counts
