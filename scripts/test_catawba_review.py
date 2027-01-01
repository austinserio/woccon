#!/usr/bin/env python3
"""The Catawba review screens: what lands where, that an answer does what it says, and that nothing settled comes back.

  .venv/bin/python scripts/test_catawba_review.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
tmp = tempfile.TemporaryDirectory()
os.environ.update(DATABASE_URL=f"sqlite:///{tmp.name}/t.db", WOCCON_UPLOAD_DIR=f"{tmp.name}/up", JWT_SECRET="test-only", EMAIL_MODE="log")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from panel_api.auth import create_access_token, hash_password  # noqa: E402
from panel_api.db import AuditLog, CanonicalLexicon, CatawbaAnswer, PendingCatawbaLexicon, SourceDocument, User, get_session_factory, init_db  # noqa: E402
from panel_api.router import api_router  # noqa: E402
from panel_api.services import catawba_answers as svc  # noqa: E402
from panel_api.services.staging_sync import import_catawba_pending_rows  # noqa: E402
from scripts.apply_catawba_answers import apply_answers  # noqa: E402

init_db()
db = get_session_factory()()
token = {}
for who, role in {"ann": "linguist", "di": "worker", "flo": "worker", "ed": "admin"}.items():
    u = User(email=f"{who}@example.org", first_name=who.title(), password_hash=hash_password("x" * 8), role=role)
    db.add(u)
    db.flush()
    token[who] = create_access_token(u.id, role)
db.add(CanonicalLexicon(woccon="wittapare", english="Fish", sort_order=0, woccon_normalized="wittapare"))
STAGING = "woccon_language/catawba_staging/not-a-real-file.json"
doc = SourceDocument(title="Test Source", source_type="catawba_staging", content_language="catawba", staging_path=STAGING, status="ready")
db.add(doc)
db.flush()


places = iter(range(100))


def entry(catawba, english, status, variants=(), suggested=None, page=1):
    image = {"page": page, "y0": 0.1, "y1": 0.2, "word": [0.1, 0.1 + next(places) / 200, 0.2, 0.7]}
    if variants:
        image["variants"] = [{"form": v} for v in variants]
    if suggested:
        image["suggested"] = suggested
    return {"catawba": catawba, "english": english, "pos": "noun", "source_page": page, "verification": {"status": status}, "source_image": image}


STAGED = [
    entry("yį·", "fish", "one_reading", page=9),
    entry("Tap", "moon", "variant_review", ["Tap", "tap."]),
    entry("sôck", "house", "needs_review_close_match", suggested="sook"),
    entry("yę'ye", "ancient", "variant_review", ["yę'ye", "yę'yę", "yęyę"]),
    entry("he-see-re", "he saw", "not_a_catawba_word"),
    entry("dape'", "one", "needs_review_not_found"),
    entry("only", "one reader", "variant_review", ["only"]),
]
sync = lambda staged=STAGED: (import_catawba_pending_rows(db, doc, {"catawba_entries": json.loads(json.dumps(staged))}), db.commit())[0]
assert sync() == 7

app = FastAPI()
app.include_router(api_router)
http = TestClient(app)


def call(who, method, path, body=None):
    r = http.request(method, "/api" + path, json=body, headers={"Authorization": f"Bearer {token[who]}"} if who else {})
    return r.status_code, r.json()


def queue(name="skim", who="di"):
    return call(who, "GET", f"/catawba-review?queue={name}")[1]


def answer(item, verdict, who="di", **k):
    return call(who, "POST", "/catawba-review/answers",
                {"answers": [{"entry_id": item["id"], "verdict": verdict, "shown_catawba": item["catawba"], "shown_english": item["english"], **k}]})


def row(english):
    db.expire_all()
    return db.query(PendingCatawbaLexicon).filter_by(english=english).one()


find = lambda q, english: next(i for i in queue(q)["items"] if i["english"] == english)

# who can use it
assert call(None, "GET", "/catawba-review")[0] == 401 and call("ann", "GET", "/catawba-review")[0] == 403
assert call("di", "GET", "/catawba-review/export")[0] == 403

# what lands where
s, c = queue(), queue("choice")
assert s["counts"] == {"skim": 3, "choice": 4, "unsure": 0}
assert [i["english"] for i in s["items"]][0] == "fish", "a meaning Woccon also has comes first, whatever its page"
assert {i["english"]: i["look_twice"] for i in s["items"]} == {"fish": False, "moon": False, "one reader": True}
real, svc.FIRST = svc.FIRST, Path(tmp.name) / "first.json"
svc.FIRST.write_text(json.dumps({"words": [{"catawba": "Tap", "english": "moon"}]}))
assert [i["english"] for i in queue()["items"]][:2] == ["moon", "fish"], "the list of words that matter most for Woccon goes ahead of everything"
svc.FIRST = real
asks = {i["english"]: (i["ask"], len(i["options"])) for i in c["items"]}
assert asks == {"house": ("which", 2), "ancient": ("which", 3), "he saw": ("language", 1), "one": ("match", 1)}, asks

# the skim: a match approves, a wrong one moves to the choice screen and stays waiting
assert answer(find("skim", "fish"), "match")[1]["skipped"] == []
assert (row("fish").status, row("fish").verification_status) == ("approved", "reviewed")
answer(find("skim", "moon"), "wrong", note="spelling")
assert row("moon").status == "pending" and find("choice", "moon")["said"] == {"verdict": "wrong", "note": "spelling", "who": "Di"}

# the choice: picking corrects and approves in one go, keeping the old spelling
house = find("choice", "house")
assert answer(house, "form", form=" ")[0] == 400 and row("house").status == "pending"
saved = answer(house, "form", form="sook")[1]["saved"]
assert (row("house").catawba, row("house").catawba_prev, row("house").status) == ("sook", "sôck", "approved")
assert answer(house, "match", who="flo")[1]["saved"] == [], "a second person's late answer doesn't overwrite the first"

# undo: only your own, and only while it is still the last word on it
assert call("flo", "POST", "/catawba-review/undo", {"ids": saved})[1]["undone"] == []
assert call("di", "POST", "/catawba-review/undo", {"ids": saved})[1]["undone"] == [house["id"]]
h = row("house")
assert (h.catawba, h.status, h.verification_status, h.catawba_prev) == ("sôck", "pending", "needs_review_close_match", None)
answer(find("choice", "house"), "form", form="sook", english="house, building")
answer(find("choice", "he saw"), "not_catawba")
answer(find("choice", "one"), "unsure", note="blurred")
assert queue()["counts"] == {"skim": 1, "choice": 2, "unsure": 1} and find("unsure", "one")["said"]["note"] == "blurred"
assert row("he saw").status == "rejected"

# two entries for one printed word: both spellings are offered, one entry is left, and undo brings the other back
twin = [entry("ó-a", "he, she", "verified", page=3), entry("o-a", "He", "verified", page=3), entry("ma", "that", "verified", page=3)]
for t, x in zip(twin, (0.5, 0.5, 0.5)):
    t["source_image"]["word"] = [x, 0.5, 0.6, 0.52]
assert sync(STAGED + twin) == 3
he = find("choice", "He")
assert set(he["options"]) == {"ó-a", "o-a"} and any(i["english"] == "that" for i in queue()["items"]), "another meaning is another word"
r = answer(he, "form", form="ó-a")[1]
assert r["duplicates"] == 1 and row("He").status == "approved" and row("he, she").status == "rejected"
assert len(call("di", "POST", "/catawba-review/undo", {"ids": r["saved"]})[1]["undone"]) == 2 and row("he, she").status == "pending"
call("di", "PATCH", f"/pending/catawba/{row('he, she').id}", {"status": "approved"})
assert answer(find("choice", "He"), "form", form="ó-a", english="he, she")[1]["duplicates"] == 1 and row("He").status == "rejected"
STAGED += twin

# a line of English under the Catawba isn't Catawba, however well it was read
STAGED += [entry("daughter-his", "his daughter", "verified", page=4), entry("ho'dye daughter-bi", "came", "verified", page=4), entry("dog", "dog", "verified", page=4), entry("go-re", "go (past tense)", "verified", page=4)]
assert sync(STAGED) == 4
assert not find("choice", "dog")["check_meaning"]
assert all(i["check_meaning"] == (row(i["english"]).verification_status or "").startswith("needs_review") for i in queue("choice")["items"] if i["ask"] != "language")
assert find("choice", "his daughter")["ask"] == find("choice", "dog")["ask"] == find("choice", "go (past tense)")["ask"] == "language" and find("skim", "came")
answer(find("choice", "dog"), "not_catawba")
assert row("dog").status == "rejected"

# a recheck of the page: found as typed with its meaning goes to the skim, the rest say what was found and nothing is approved
def rechecked_entry(catawba, english, form, page, **k):
    e = entry(catawba, english, "needs_review_close_match", suggested=form, page=page)
    e["source_image"]["recheck"] = k
    return e


STAGED += [
    rechecked_entry("sáko", "above", "sáko", 5, means="yes"),
    rechecked_entry("sako", "over", "sakó", 5, means="yes", also=["säko"]),
    rechecked_entry("yəsa're", "say", "yąsa're", 5, means="other", printed="get drunk"),
    rechecked_entry("impí", "person", "impí", 5, why="Not beside that meaning."),
    rechecked_entry("listen-ehè?", "listen (question)", "listen-ehè?", 5, english_line=True, why="An English line."),
    {**entry("dᴜksá", "back again", "one_reading", page=5), "catawba_prev": "dᴜksa"},
]
STAGED[-1]["source_image"]["read_also"] = ["dᴜksą́"]
assert sync(STAGED) == 6
assert find("skim", "above")["others"] == [] and row("above").status == "pending"
assert set(find("skim", "back again")["others"]) == {"dᴜksa", "dᴜksą́"}
over = find("choice", "over")
assert set(over["options"]) == {"sako", "sakó", "säko"} and not over["check_meaning"] and over["others"] == []
say = find("choice", "say")
assert say["check_meaning"] and set(say["meanings"]) == {"say", "get drunk"}
assert (find("choice", "person")["ask"], find("choice", "person")["check_meaning"], find("choice", "person")["why"]) == ("match", True, "Not beside that meaning.")
assert find("choice", "listen (question)")["ask"] == "language"
answer(say, "form", form="yąsa're", english="get drunk")
assert (row("get drunk").catawba, row("get drunk").status) == ("yąsa're", "approved")
answer(find("skim", "above"), "wrong", note="spelling")
assert find("choice", "above")["said"], "a person's Wrong outranks the recheck"

# the old list still works, and is recorded the same way
r = row("ancient")
assert call("di", "PATCH", f"/pending/catawba/{r.id}", {"catawba": "yę'yę"})[1]["status"] == "modified"
assert call("di", "PATCH", f"/pending/catawba/{r.id}", {"status": "approved"})[1]["status"] == "approved"

# a deploy brings back the old files: nothing settled returns, no correction is lost
db.expire_all()
before = {x.id: (x.catawba, x.english, x.status, x.verification_status) for x in db.query(PendingCatawbaLexicon)}
assert sync() == 0, "a corrected word must not come back under its old spelling"
db.expire_all()
after = {x.id: (x.catawba, x.english, x.status, x.verification_status) for x in db.query(PendingCatawbaLexicon)}
assert after == before, [(before.get(k), after.get(k)) for k in before.keys() | after.keys() if before.get(k) != after.get(k)]
r = row("one reader")
call("di", "PATCH", f"/pending/catawba/{r.id}", {"catawba": "ónly"})
assert sync() == 0 and row("one reader").catawba == "ónly", "an edit that isn't approved yet survives too"

# the record, and carrying it to the staging files
out = call("ed", "GET", "/catawba-review/export")[1]["answers"]
assert all(a["who"] == "Di" and a["staging_path"] == STAGING for a in out)
staged = json.loads(json.dumps(STAGED))
did, lost = apply_answers(staged, out)
now = {e["english"]: (e["catawba"], e["verification"]["status"]) for e in staged}
assert not lost and now["house, building"] == ("sook", "reviewed") and now["fish"] == ("yį·", "reviewed"), (did, now)
assert now["ancient"] == ("yę'yę", "reviewed") and now["he saw"][1] == "not_a_catawba_word"
assert now["moon"][1] == "variant_review" and now["one"][1] == "needs_review_not_found", "wrong and unsure settle nothing"
again = json.dumps(staged, ensure_ascii=False)
apply_answers(staged, out)
assert [(e["catawba"], e["english"]) for e in staged] == [(e["catawba"], e["english"]) for e in json.loads(again)], "applying twice changes nothing"
assert sync(staged) == 0, "the caught-up files match the panel"
assert db.query(AuditLog).filter_by(entity_type="catawba_answers").count() >= 6 and db.query(CatawbaAnswer).filter(CatawbaAnswer.undone_at.isnot(None)).count() == 3
print("catawba review: all checks passed")
