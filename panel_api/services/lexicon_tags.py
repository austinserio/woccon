"""Fill in missing teaching tags on dictionary words. A tag that is already there is never changed: a person may have set it."""
import logging

from sqlalchemy import or_
from sqlalchemy.orm import Session

from panel_api.db import CanonicalLexicon, PendingLexicon
from panel_api.services.lexicon_classifier import classify_lexicon_entry

log = logging.getLogger("lexicon_tags")
TAGS = ("teaching_unit", "word_class", "lesson_band")


def fill_missing_tags(db: Session) -> dict:
    counts = {}
    for name, table in (("approved", CanonicalLexicon), ("pending", PendingLexicon)):
        rows = db.query(table).filter(or_(*(getattr(table, t).is_(None) for t in TAGS))).all()
        for row in rows:
            tags = classify_lexicon_entry(row.woccon, row.english, row.pos, getattr(row, "source", None))
            base = db.get(CanonicalLexicon, row.base_entry_id) if getattr(row, "base_entry_id", None) else None
            if tags["teaching_unit"] == "other" and base and base.teaching_unit not in (None, "other"):
                tags |= {"teaching_unit": base.teaching_unit, "lesson_band": base.lesson_band or tags["lesson_band"]}      # a variant follows its base word
            for t in TAGS:
                if getattr(row, t) is None:
                    setattr(row, t, tags[t])
        counts[name] = len(rows)
    db.commit()
    if any(counts.values()):
        log.info("Filled missing teaching tags: %s", counts)
    return counts
