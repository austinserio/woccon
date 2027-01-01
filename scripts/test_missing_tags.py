#!/usr/bin/env python3
"""Filling in missing tags leaves every tag that is already there alone, on words and on rules."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
tmp = tempfile.TemporaryDirectory()
os.environ.update(DATABASE_URL=f"sqlite:///{tmp.name}/t.db", JWT_SECRET="test-only")

from panel_api.db import CanonicalLexicon, CanonicalRule, get_session_factory, init_db  # noqa: E402
from panel_api.routes.lexicon import router  # noqa: E402
from panel_api.services.lexicon_tags import fill_missing_tags  # noqa: E402
from panel_api.services.reclassify import reclassify_all_grammar  # noqa: E402

init_db()
db = get_session_factory()()
word = lambda w, e, pos="noun", **k: CanonicalLexicon(woccon=w, english=e, pos=pos, woccon_normalized=w, sort_order=0, **k)
db.add_all([word("a", "dog", teaching_unit="motion", word_class="verb", lesson_band="advanced"), word("b", "dog"), word("c", "dog", teaching_unit="motion"),
            CanonicalRule(category="grammar", content="Verbs come last.", sort_order=0, grammar_domain="semantics", pos_tag="noun", construction_type="negation"),
            CanonicalRule(category="grammar", content="Verbs come last in the sentence.", sort_order=1)])
db.commit()
assert fill_missing_tags(db) == {"approved": 2, "pending": 0} and fill_missing_tags(db) == {"approved": 0, "pending": 0}
a, b, c = db.query(CanonicalLexicon).order_by(CanonicalLexicon.woccon).all()
assert (a.teaching_unit, a.word_class, a.lesson_band) == ("motion", "verb", "advanced") and c.teaching_unit == "motion" and c.word_class == "noun"
assert b.teaching_unit == "animals" and b.word_class == "noun" and b.lesson_band
assert reclassify_all_grammar(db, untagged_only=True) == {"canonical": 1, "pending": 0}
one, two = db.query(CanonicalRule).order_by(CanonicalRule.sort_order).all()
assert (one.grammar_domain, one.pos_tag, one.construction_type) == ("semantics", "noun", "negation") and two.grammar_domain
assert not any("reclassify" in r.path for r in router.routes)
print("missing tags: ok")
