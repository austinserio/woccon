"""A staging file attaches to the scan already in the library instead of listing the source twice.

  .venv/bin/python scripts/test_staging_sync.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from panel_api.db import Base, SourceDocument
from panel_api.services.staging_sync import _ensure_staging_document


def attach(existing_language, file_language, source_type="drive_link", staging_path=None):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    old = SourceDocument(title="Scan", source_type=source_type, drive_file_id="abc", content_language=existing_language,
                         staging_path=staging_path, status="ready")
    db.add(old)
    db.flush()
    doc, created = _ensure_staging_document(db, "x/new.json", {"source_path": "Catawba Language/New-2004.pdf", "drive_file_id": "abc"}, file_language)
    return created, doc.id == old.id, old.content_language


assert attach("context", "catawba") == (False, True, "catawba"), "background scan takes its Catawba words"
assert attach("catawba", "catawba") == (False, True, "catawba")
assert attach("woccon", "catawba") == (True, False, "woccon"), "a Woccon source never takes Catawba words"
assert attach("context", "woccon") == (True, False, "context"), "background never becomes Woccon"
assert attach("context", "catawba", "context_staging", "x/old.json") == (True, False, "context"), "a file with its own entries stays apart"
print("staging sync: 5 checks passed")
