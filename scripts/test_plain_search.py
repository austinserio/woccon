#!/usr/bin/env python3
"""Dictionary search with and without the special marks, on every tab. Uses a throwaway database."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from panel_api import db as D  # noqa: E402
from panel_api.router import api_router  # noqa: E402
from panel_api.services.plain_search import plain  # noqa: E402

assert plain("nᴀmá·yaʔ") == plain("nama ya") == "namaya" and plain("číra·ʔ") == plain("chira") == plain("tcira") and plain("šu") == plain("shu")
assert plain("ʔ·") == "" and plain("ą́") == plain("ą\u0301") == "a"

D.Base.metadata.create_all(D.get_engine())
s = D.get_session_factory()()
s.add(D.SourceDocument(id="doc", title="A", source_type="upload", content_language="catawba"))
for w, e, st in (("nᴀmá·yaʔ", "canoe", "approved"), ("yą́ʔye", "water", "approved"), ("wa·tərą́ʔ", "float", "approved"), ("kə́ne", "see", "approved"),
                 ("bá·ra·", "bad 100%", "approved"), ("nᴀmá·yʔ", "hidden canoe", "pending")):
    s.add(D.PendingCatawbaLexicon(source_document_id="doc", catawba=w, english=e, status=st))
for w, e in (("yą́pį", "fire"), ("Yaupe", "fire"), ("ta·ką́", "goose")):
    s.add(D.CanonicalLexicon(woccon=w, english=e, woccon_normalized=w.lower(), is_base_entry=True))
s.commit()
app = FastAPI()
app.include_router(api_router)
c = TestClient(app)


def catawba(q, **k):
    j = c.get("/api/pending/catawba/dictionary", params={"q": q, **k}).json()
    assert j["total"] == len(j["items"])
    return [x["catawba"] for x in j["items"]]


assert catawba("namaya") == catawba("NAMAYA") == catawba("nᴀmá·yaʔ") == catawba("má·ya") == ["nᴀmá·yaʔ"]       # and never the unapproved one
assert catawba("námaya") == ["nᴀmá·yaʔ"]                                                                     # marks typed differently: no exact match, so found without them
assert catawba("kane") == catawba("kene") == catawba("kune") == catawba("kəne") == ["kə́ne"]
assert catawba("water") == ["yą́ʔye", "wa·tərą́ʔ"]                                                            # the English meaning first, then the look-alike
assert catawba("waterə")[0] == "wa·tərą́ʔ" and catawba("ya") == ["nᴀmá·yaʔ", "yą́ʔye"]
assert catawba("canoe") == ["nᴀmá·yaʔ"] and catawba("zzz") == [] and catawba("·") and len(catawba("")) == 5
assert catawba("namaya", dialect="saraw") == []
assert all(isinstance(catawba(q), list) for q in ("(", "[a", "100%", "a.b"))                                       # typed punctuation doesn't break it
for path in ("/api/lexicon", "/api/lexicon/base"):
    find = lambda q, **k: [x["woccon"] for x in c.get(path, params={"q": q, **k}).json()["items"]]
    assert find("yapi") == find("yą́pį") == ["yą́pį"] and find("taka") == ["ta·ką́"] and sorted(find("fire", sort="english")) == ["Yaupe", "yą́pį"]
assert [x["woccon"] for g in c.get("/api/lexicon/grouped", params={"q": "yapi"}).json() for x in g["entries"]] == ["yą́pį"]
print("ok")
