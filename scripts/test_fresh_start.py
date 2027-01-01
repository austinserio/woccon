#!/usr/bin/env python3
"""A new, empty database fills itself from the approved words and rules when PANEL_IMPORT_COMMUNITY is on."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
tmp = tempfile.TemporaryDirectory()
WORDS, RULES = "woccon_language/dictionary_unified.json", "woccon_language/rules_unified.json"
os.environ.update(DATABASE_URL=f"sqlite:///{tmp.name}/t.db", PANEL_IMPORT_COMMUNITY="true", WOCCON_DICTIONARY_PATH=WORDS, WOCCON_RULES_PATH=RULES)

from panel_api.db import CanonicalLexicon, CanonicalRule, get_session_factory, init_db  # noqa: E402
from panel_api.services.bootstrap import import_canonical_if_empty  # noqa: E402

init_db()
db = get_session_factory()()
got = import_canonical_if_empty(db)
rules = json.loads(Path(RULES).read_text(encoding="utf-8"))
assert got["lexicon_imported"] == db.query(CanonicalLexicon).count() == len(json.loads(Path(WORDS).read_text(encoding="utf-8"))["lexicon"]), got
assert got["rules_imported"] == db.query(CanonicalRule).count() == sum(len(rules[f"community_{k}_notes"]) for k in ("grammar", "pronunciation", "cultural")), got
assert import_canonical_if_empty(db)["skipped"]
print("fresh start: ok")
