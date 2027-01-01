#!/usr/bin/env python3
"""The Cloudflare copy answers like the app, and never holds words that need a sign-in. Needs Node 22.13 or later.

    python scripts/test_public_copy.py                      # a small throwaway database
    python scripts/test_public_copy.py --db data/woccon.db  # a throwaway copy of a real one
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
ap = argparse.ArgumentParser()
ap.add_argument("--db")
args = ap.parse_args()
tmp = Path(tempfile.mkdtemp())
if args.db:
    shutil.copyfile(args.db, tmp / "t.db")
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/t.db"

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402

import check_public_copy as check  # noqa: E402
from panel_api import db as D  # noqa: E402
from panel_api.router import api_router  # noqa: E402

D.init_db()
s = D.get_session_factory()()
if not args.db:
    s.add(D.SourceDocument(id="doc", title="A", source_type="upload", content_language="catawba"))
    for i, (w, e, d) in enumerate((("nᴀmá·yaʔ", "canoe", "esaw"), ("yą́ʔye", "water", None), ("wa·tərą́ʔ", "float", "saraw"), ("kə́ne", "see", "saraw_speaker"),
                                   ("bá·ra·", "bad 100%", None), ("číra·ʔ", "Water bird", "saraw"), ("suk", "house", None))):
        s.add(D.PendingCatawbaLexicon(id=f"c{i}", source_document_id="doc", catawba=w, english=e, status="approved", dialect=d))
    for i, (w, e) in enumerate((("yą́pį", "fire"), ("Yaupe", "firewood"), ("ta·ką́", "goose"), ("tauh-he", "dog"), ("yau", "fire"))):
        s.add(D.CanonicalLexicon(id=f"w{i}", woccon=w, english=e, woccon_normalized=w.lower(), is_base_entry=i != 4, base_entry_id="w0" if i == 4 else None))
s.commit()
# Words nobody may read without signing in, in a source of their own and in one that is public.
s.add(D.SourceDocument(id="kept", title="KEPT-SOURCE", source_type="upload", content_language="catawba"))
public = s.query(D.PendingCatawbaLexicon.source_document_id).filter_by(status="approved").first()[0]
for st in ("pending", "modified", "rejected", "signed_in"):
    for doc in ("kept", public):
        s.add(D.PendingCatawbaLexicon(source_document_id=doc, catawba=f"hidden-{st}", english="water", status=st))
s.commit()
s.close()

(tmp / "dist").mkdir()
(tmp / "dist" / "index.html").write_text("<body></body>")
subprocess.run([sys.executable, str(ROOT / "scripts/export_public_copy.py"), "--out", str(tmp / "out"), "--panel-dist", str(tmp / "dist")],
               check=True, stdout=subprocess.DEVNULL)
for f in (tmp / "out").rglob("*"):
    if f.suffix in (".sql", ".json"):
        text = f.read_text()
        assert "hidden-" not in text and "KEPT-SOURCE" not in text, f"{f.name} holds words that need a sign-in"

app = FastAPI()
app.include_router(api_router)
server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.05)
real = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
node = subprocess.Popen(["node", "--no-warnings", str(ROOT / "cloudflare/test/serve-copy.mjs"), str(tmp / "out")], stdout=subprocess.PIPE, text=True)
try:
    copy = f"http://127.0.0.1:{int(node.stdout.readline())}"
    for st in ("pending", "modified", "rejected", "signed_in", "Approved", ""):
        assert check.get(copy, f"/api/pending/catawba/dictionary?status={st}")[0] == 401, st
    sys.argv = ["check", "--real", real, "--copy", copy, "-v"]
    result = check.main()
finally:
    node.terminate()
    server.should_exit = True
    shutil.rmtree(tmp, ignore_errors=True)
assert result == 0, "the copy and the app differ"
print("ok")
