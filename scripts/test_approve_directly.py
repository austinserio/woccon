#!/usr/bin/env python3
"""Approving puts a word or rule straight in and the bot reads it a moment later; an edit alone doesn't."""
import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
tmp = tempfile.TemporaryDirectory()
os.environ.update(DATABASE_URL=f"sqlite:///{tmp.name}/t.db", WOCCON_UPLOAD_DIR=f"{tmp.name}/up", JWT_SECRET="test-only", EMAIL_MODE="log")

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from panel_api.auth import create_access_token, hash_password  # noqa: E402
from panel_api.db import AuditLog, CanonicalLexicon, CanonicalRule, PendingLexicon, PendingRule, SourceDocument, User, get_session_factory, init_db  # noqa: E402
from panel_api.router import api_router  # noqa: E402
from panel_api.services import bot_refresh  # noqa: E402

bot_refresh.SETTLE_SECONDS, bot_refresh.RETRY_SECONDS = 0.2, 0.2


class Bot:
    reads, broken = 0, 0
    words: dict = {}
    rules: list = []

    def reload_language_data(self, dictionary, rules, source):
        self.reads += 1
        if self.broken:
            self.broken -= 1
            raise RuntimeError("no database for a moment")
        self.words = {e["woccon"]: e["english"] for e in dictionary["lexicon"]}
        self.rules = [n["text"] for n in rules["community_grammar_notes"]]


def soon(check):
    end = time.time() + 8
    while not check():
        assert time.time() < end, "the bot didn't pick it up"
        time.sleep(0.05)


init_db()
db = get_session_factory()()
token = {}
for who, role in {"ann": "linguist", "di": "worker", "ed": "admin"}.items():
    u = User(email=f"{who}@example.org", first_name=who.title(), password_hash=hash_password("x" * 8), role=role)
    db.add(u)
    db.flush()
    token[who] = create_access_token(u.id, role)
catawba = SourceDocument(title="A Catawba book", source_type="upload", content_language="catawba", status="completed")
db.add_all([catawba, CanonicalLexicon(woccon="zaba", english="test base", woccon_normalized="zaba", is_base_entry=True), CanonicalRule(category="grammar", content="first rule", sort_order=4)])
db.commit()

with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
app = FastAPI()
app.include_router(api_router)
server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.05)
bot = Bot()
bot_refresh.keep_fresh(bot)


def call(who, method, path, body=None):
    h = {"Content-Type": "application/json", "Authorization": f"Bearer {token[who]}"}
    q = urllib.request.Request(f"http://127.0.0.1:{port}/api{path}", method=method, headers=h, data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(q) as r:
            return r.status, json.loads(r.read() or "null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or "null")


def add(table, **kw):
    row = table(**kw)
    db.add(row)
    db.commit()
    return row.id


def entries(word):
    db.expire_all()
    return db.query(CanonicalLexicon).filter_by(woccon_normalized=word).all()


# an edit alone waits, and the bot isn't bothered; approving puts it in as edited, and the bot has it
w = add(PendingLexicon, woccon="zeeno", english="test one")
assert call("di", "PATCH", f"/pending/lexicon/{w}", {"english": "test two"})[1]["status"] == "modified"
time.sleep(0.6)
assert not entries("zeeno") and bot.reads == 0
assert call("ann", "PATCH", f"/pending/lexicon/{w}", {"status": "approved"})[0] == 403
assert call("di", "PATCH", f"/pending/lexicon/{w}", {"status": "approved"})[1]["status"] == "committed"
assert [e.english for e in entries("zeeno")] == ["test two"]
soon(lambda: bot.words.get("zeeno") == "test two")

# someone with the same list open can't approve it again or reject it
for status in ("approved", "rejected"):
    code, said = call("ed", "PATCH", f"/pending/lexicon/{w}", {"status": status})
    assert code == 409 and "already approved" in said["detail"]

# approving a word that is already there updates it, and the audit log keeps what it said and who changed it
w = add(PendingLexicon, woccon="Zeeno", english="test three")
call("ed", "PATCH", f"/pending/lexicon/{w}", {"status": "approved"})
assert [e.english for e in entries("zeeno")] == ["test three"]
log = db.query(AuditLog).filter_by(entity_type="canonical_lexicon", action="approve").order_by(AuditLog.created_at.desc()).first()
assert json.loads(log.payload_json)["before"]["english"] == "test two" and db.get(User, log.user_id).first_name == "Ed"

# a word in the base vocabulary keeps its entry and gains a variant
w = add(PendingLexicon, woccon="zaba", english="test spelling")
call("di", "PATCH", f"/pending/lexicon/{w}", {"status": "approved"})
base, variant = sorted(entries("zaba"), key=lambda e: not e.is_base_entry)
assert base.english == "test base" and variant.english == "test spelling" and variant.base_entry_id == base.id
w = add(PendingLexicon, woccon="zolu", english="test new", match_status="unmatched")
assert call("di", "POST", f"/pending/lexicon/{w}/promote-base")[1]["status"] == "committed"
assert [e.is_base_entry for e in entries("zolu")].count(True) == 1
soon(lambda: "zolu" in bot.words)

# a run of rules goes in once each, in order after the others, and is far fewer reads than rules
ids = [add(PendingRule, category="grammar", content=f"rule {i}") for i in range(12)]
before = bot.reads
assert call("di", "PATCH", f"/pending/rules/{ids[0]}", {"status": "approved"})[0] == 200
assert call("di", "POST", "/pending/rules/bulk", {"ids": ids, "status": "approved"})[1] == {"updated": 11}
assert call("di", "POST", "/pending/rules/bulk", {"ids": ids, "status": "approved"})[1] == {"updated": 0}
soon(lambda: bot.rules == ["first rule"] + [f"rule {i}" for i in range(12)])
assert bot.reads - before <= 2, bot.reads - before

# Catawba can't come in this way, and a refused approval leaves nothing behind
w = add(PendingLexicon, woccon="zipa", english="test", source_document_id=catawba.id)
r = add(PendingRule, category="grammar", content="a Catawba rule", source_document_id=catawba.id)
assert call("di", "PATCH", f"/pending/lexicon/{w}", {"status": "approved"})[0] == 400
assert call("di", "POST", "/pending/rules/bulk", {"ids": [r], "status": "approved"})[0] == 400
assert not entries("zipa") and db.query(CanonicalRule).filter_by(content="a Catawba rule").count() == 0
assert db.get(PendingLexicon, w).status == "pending"

# rejecting puts nothing in; editing, reordering and deleting what is already approved reach the bot too
w = add(PendingLexicon, woccon="zonk", english="test")
call("di", "PATCH", f"/pending/lexicon/{w}", {"status": "rejected"})
assert not entries("zonk")
call("di", "PATCH", f"/lexicon/{entries('zeeno')[0].id}", {"english": "test four"})
soon(lambda: bot.words.get("zeeno") == "test four")
order = [r.id for r in db.query(CanonicalRule).order_by(CanonicalRule.sort_order.desc())]
call("di", "PATCH", "/rules/reorder", {"category": "grammar", "ordered_ids": order})
soon(lambda: bot.rules[-1] == "first rule")
assert call("di", "DELETE", f"/lexicon/{entries('zeeno')[0].id}")[0] == 204
soon(lambda: "zeeno" not in bot.words)

# a read that fails is tried again, and the approval itself still stands
bot.broken = 2
w = add(PendingLexicon, woccon="zedi", english="test")
assert call("di", "PATCH", f"/pending/lexicon/{w}", {"status": "approved"})[0] == 200
soon(lambda: "zedi" in bot.words)

assert call("ed", "POST", "/admin/commit", {})[0] in (404, 405) and call("ed", "GET", "/admin/commit/preview")[0] == 404
print("approve directly: ok")
