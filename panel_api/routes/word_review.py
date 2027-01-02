"""The Reconstruction page: suggested words, word parts, unexplained words and leads, with each reviewer's answers.

The items come from woccon_language/word_review.json (scripts/build_word_review.py). Answers are kept in their own table:
nothing here can change the dictionary or the rules. A reviewer sees other people's answers on an item only after saving
their own, so that the answers are independent. Admins see them all, and only they approve or reject a suggested word.
Admins also settle each piece, and apart from it whether its Catawba match is related: agreed, not agreed or needs more evidence, with a reason. A suggested word is sent only when every piece in it
is settled as agreed, so that people agree on the pieces before words are made from them.
A community member can read the page and answers nothing. They see what has been decided, but not who answered what.
An approval is recorded and nothing more: the dictionary holds recorded words, and the bot treats what is in it as attested.
"""
import functools
import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from panel_api.db import PendingCatawbaLexicon, PendingLexicon, PendingRule, SuggestedWordDecision, User, WordReviewAnswer
from panel_api.deps import CurrentUser, DbSession, RequireAdmin, RequireLinguist, can_answer, is_worker
from panel_api.services import catawba_grammar, comparative_links
from panel_api.services.audit import write_audit
from panel_api.user_display import user_display_name

router = APIRouter(prefix="/word-review", tags=["word-review"])
FILE = Path(__file__).resolve().parents[2] / "woccon_language" / "word_review.json"
IDEAS = ("idea", "none")      # asked "do you know one?" rather than "is this right?"
AGREE = ("agree", "disagree", "unsure")
SETTLED = ("agreed", "not_agreed", "needs_more")
DECISIONS = {"suggest": ("approved", "rejected"), "part": SETTLED, "relative": SETTLED}      # what an admin can say, by kind of item


@functools.lru_cache(maxsize=1)
def content() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


def _choices(item: dict) -> tuple:
    return IDEAS if item["kind"] in ("word", "rest") or item.get("match") == "other" else AGREE


def _agreed(db) -> set[str]:
    """Pieces an admin has settled as agreed, as they stand now: one whose evidence has changed since has to be settled again."""
    now = {i["id"]: i["version"] for s in content()["sections"] if s["id"] == "parts" for i in s["items"]}
    return {d.item_id for d in db.query(SuggestedWordDecision).filter_by(decision="agreed") if now.get(d.item_id) == d.item_version}


def shown(db) -> dict:
    """The page without the suggested words that still wait for a piece. A word with a part nobody can agree on (worked out from Catawba) waits too."""
    agreed = _agreed(db)
    ready = {w for w, n in content()["needs"].items() if not n["no_piece"] and set(n["pieces"]) <= agreed}
    sections = [{**s, "items": [i for i in s["items"] if i["id"] in ready]} if s["id"] == "suggested" else s for s in content()["sections"]]
    return {"strongest": content()["strongest"], "pairs": content()["pairs"], "sections": [s for s in sections if s["items"]]}


def _items(db) -> dict:
    return {i["id"]: i for s in shown(db)["sections"] for i in s["items"]}


class AnswerIn(BaseModel):
    item_id: str = Field(max_length=128)
    verdict: Literal["agree", "disagree", "unsure", "idea", "none"]
    reason: str = Field("", max_length=5000)
    reading: str = Field("", max_length=1000)
    source: str = Field("", max_length=1000)


def _out(a: WordReviewAnswer, name: str | None, mine: bool, items: dict) -> dict:
    now = items.get(a.item_id)
    return {
        "item_id": a.item_id,
        "who": name or "Unknown",
        "mine": mine,
        "verdict": a.verdict,
        "first_verdict": a.first_verdict,
        "reason": a.reason,
        "reading": a.reading,
        "source": a.source,
        "item_changed": bool(now) and now["version"] != a.item_version,
        "updated_at": a.updated_at,
    }


def _decisions(db, user: User, item_id: str | None = None) -> list[dict]:
    """Shown on the same terms as other people's answers: to an admin, or once you've given your own. A community member gives none, so they see every decision.

    A relative settled as related or not is shown to everyone, because that takes it off everyone's list. One that needs more evidence, or whose evidence has changed, is still open."""
    q = db.query(SuggestedWordDecision, User).join(User, User.id == SuggestedWordDecision.user_id)
    if item_id:
        q = q.filter(SuggestedWordDecision.item_id == item_id)
    items = _items(db)
    mine = {i for i, in db.query(WordReviewAnswer.item_id).filter_by(user_id=user.id)}
    closed = lambda d: d.decision != "needs_more" and d.item_id in items and items[d.item_id]["kind"] == "relative" and items[d.item_id]["version"] == d.item_version
    return [{"item_id": d.item_id, "decision": d.decision, "note": d.note, "form": d.form, "who": user_display_name(u), "decided_at": d.decided_at,
             "item_changed": d.item_id in items and items[d.item_id]["version"] != d.item_version}
            for d, u in q.all() if user.role == "admin" or not can_answer(user) or d.item_id in mine or closed(d)]


def _answers(db, user: User, item_id: str | None = None) -> list[dict]:
    q = db.query(WordReviewAnswer, User).join(User, User.id == WordReviewAnswer.user_id)
    if item_id:
        q = q.filter(WordReviewAnswer.item_id == item_id)
    rows, items = q.order_by(WordReviewAnswer.created_at).all(), _items(db)
    answered = {a.item_id for a, u in rows if u.id == user.id}
    return [_out(a, user_display_name(u), u.id == user.id, items) for a, u in rows if user.role == "admin" or a.item_id in answered]


@router.get("")
def get_review(db: DbSession, user: CurrentUser):
    return {**shown(db), "answers": _answers(db, user), "decisions": _decisions(db, user)}


@router.put("/answer")
def save_answer(body: AnswerIn, db: DbSession, user: RequireLinguist):
    item = _items(db).get(body.item_id)
    if not item:
        raise HTTPException(status_code=404, detail="That item is no longer on the page. Reload to see the current list.")
    if body.verdict not in _choices(item):
        raise HTTPException(status_code=400, detail="That answer doesn't fit this kind of item")
    said = {k: getattr(body, k).strip() for k in ("reason", "reading", "source")}
    if body.verdict == "idea" and not (said["reason"] or said["reading"]):
        raise HTTPException(status_code=400, detail="Please write your idea before saving")
    row = db.query(WordReviewAnswer).filter_by(item_id=body.item_id, user_id=user.id).first()
    if not row:
        row = WordReviewAnswer(item_id=body.item_id, user_id=user.id, first_verdict=body.verdict)
        db.add(row)
    row.verdict, row.item_version = body.verdict, item["version"]
    for k, v in said.items():
        setattr(row, k, v)
    db.flush()
    write_audit(db, entity_type="word_review", entity_id=row.id, action="answer", user_id=user.id, payload={"item_id": body.item_id, "verdict": body.verdict, **said})
    db.commit()
    return {"answers": _answers(db, user, body.item_id), "decisions": _decisions(db, user, body.item_id)}


class DecisionIn(BaseModel):
    item_id: str = Field(max_length=128)
    decision: Literal["approved", "rejected", "agreed", "not_agreed", "needs_more", "undecided"]
    version: str = Field(max_length=16)
    note: str = Field("", max_length=5000)


@router.put("/decision")
def decide(body: DecisionIn, db: DbSession, admin: RequireAdmin):
    """Approve or reject a suggested word, or settle a piece or its relative. Settling needs a reason, because later work is built on it."""
    item = _items(db).get(body.item_id)
    if not item or item["kind"] not in DECISIONS:
        raise HTTPException(status_code=404, detail="That isn't something to decide on the page. Reload to see the current list.")
    if body.version != item["version"]:
        raise HTTPException(status_code=409, detail="This entry has changed since you opened the page. Reload and look again.")
    if body.decision not in (*DECISIONS[item["kind"]], "undecided"):
        raise HTTPException(status_code=400, detail="That decision doesn't fit this kind of item")
    if item["kind"] != "suggest" and body.decision != "undecided" and not body.note.strip():
        raise HTTPException(status_code=400, detail="Please give the reason before saving")
    row = db.get(SuggestedWordDecision, body.item_id)
    if body.decision == "undecided":
        if row:
            db.delete(row)
    else:
        if not row:
            row = SuggestedWordDecision(item_id=body.item_id)
            db.add(row)
        row.decision, row.note, row.form = body.decision, body.note.strip(), item["title"]
        row.item_version, row.user_id = item["version"], admin.id
    write_audit(db, entity_type={"suggest": "suggested_word", "part": "word_piece", "relative": "piece_relative"}[item["kind"]], entity_id=body.item_id[:36], action=body.decision, user_id=admin.id,
                payload={"item_id": body.item_id, "form": item["title"], "version": item["version"], "note": body.note.strip()})
    db.commit()
    return {"decisions": _decisions(db, admin, body.item_id)}


@router.get("/counts")
def counts(db: DbSession, user: RequireLinguist):
    """What is waiting in each area, for the numbers in the menu. Linguists get only their own."""
    words = {i["id"]: i["version"] for i in _items(db).values() if i["kind"] == "suggest"}
    mine = {i for i, in db.query(WordReviewAnswer.item_id).filter_by(user_id=user.id)}
    done = {d.item_id for d in db.query(SuggestedWordDecision) if words.get(d.item_id) == d.item_version} if user.role == "admin" else mine
    out = {"pieces": len(set(content()["strongest"]) - mine), "suggested": len(set(words) - done)}
    if is_worker(user):
        waiting = lambda t: db.query(t).filter(t.status.in_(["pending", "modified"])).count()
        out |= {"rules": waiting(PendingRule), "lexicon": waiting(PendingLexicon), "catawba": waiting(PendingCatawbaLexicon),
                "links": comparative_links.load_stats()["open"], "catawba_grammar": catawba_grammar.grammar_stats()["pending"]}
    return out
