"""The Catawba review screens: skim the words whose readings agree, choose where they don't (services/catawba_answers.py)."""
import collections
import json
from datetime import datetime, timezone
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from panel_api.db import CatawbaAnswer, PendingCatawbaLexicon, SourceDocument, User
from panel_api.deps import DbSession, RequireAdmin, RequireWorker
from panel_api.services import catawba_answers as svc
from panel_api.services.audit import write_audit
from panel_api.user_display import user_display_name

router = APIRouter(prefix="/catawba-review", tags=["catawba-review"])
Queue = Literal["skim", "choice", "unsure"]


def _source(doc: Optional[SourceDocument]) -> str:
    if not doc:
        return "Unknown source"
    name = doc.short_title or doc.title
    return f"{name} {doc.year}" if doc.year and str(doc.year) not in name else name


def _item(x: dict, people: dict) -> dict:
    row, loc, last = x["row"], x["loc"], x["last"]
    forms = svc.spellings(row, loc, x["rivals"])
    status = row.verification_status or ""
    recheck = svc.rechecked(loc)
    language = status == "not_a_catawba_word" or x["english"] or bool(recheck.get("english_line"))
    check_meaning = status.startswith("needs_review") and not language and recheck.get("means") != "yes"
    distinct = list({svc.loose(f): f for f in reversed(forms)}.values()) if x["queue"] == "skim" or language else forms
    return {
        "id": row.id,
        "catawba": row.catawba,
        "english": row.english,
        "source": _source(x["doc"]),
        "page": loc.get("page") or row.source_page,
        "location": loc or ({"page": row.source_page, "y0": 0, "y1": 1} if row.source_page else None),
        "options": svc.shuffled(row.id, distinct),
        "ask": "language" if language else "which" if len(distinct) > 1 else "match",
        # The page has something close, which may be another word: its spelling can be right and this meaning wrong.
        "check_meaning": check_meaning,
        # The page prints other words beside it than the ones we have: both are offered, in no telling order.
        "meanings": svc.shuffled(row.id, [row.english, recheck["printed"]]) if check_meaning and recheck.get("printed") else [],
        "why": recheck.get("why"),
        # How else it has been read, to point out the letters in doubt. With several options, those show it themselves.
        "others": svc.other_readings(row, loc, x["rivals"]) if len(distinct) == 1 else [],
        # Only one of two readers saw it this way, or its meaning isn't printed beside it (page_reread/apply.py).
        "look_twice": x["queue"] == "skim" and status == "variant_review" and len(loc.get("variants") or []) == 1,
        "said": {"verdict": last.verdict, "note": last.note, "who": people.get(last.user_id, "Someone")} if last else None,
    }


@router.get("")
def get_queue(db: DbSession, user: RequireWorker, queue: Queue = "skim", document_id: Optional[str] = None, limit: int = Query(24, ge=1, le=60)):
    words = svc.waiting(db)
    counts = collections.Counter(x["queue"] for x in words)
    mine = [x for x in words if x["queue"] == queue]
    if queue == "unsure":  # someone who can't tell either sends it to the back
        mine.sort(key=lambda x: x["last"].created_at)
    per = collections.Counter(x["row"].source_document_id for x in mine)
    docs = {x["row"].source_document_id: x["doc"] for x in mine}
    shown = [x for x in mine if not document_id or x["row"].source_document_id == document_id]
    page = shown[:limit]
    ids = {x["last"].user_id for x in page if x["last"]}
    people = {u.id: user_display_name(u) for u in db.query(User).filter(User.id.in_(ids))} if ids else {}
    return {
        "counts": {q: counts.get(q, 0) for q in ("skim", "choice", "unsure")},
        "total": len(shown),
        "useful": sum(x["useful"] for x in shown),
        "sources": sorted(({"id": i, "title": _source(docs[i]), "count": n} for i, n in per.items() if i), key=lambda s: s["title"]),
        "items": [_item(x, people) for x in page],
    }


class AnswerIn(BaseModel):
    entry_id: str = Field(max_length=36)
    verdict: Literal["match", "form", "wrong", "unsure", "not_catawba"]
    # What the reviewer was looking at. If the word has changed since, the answer isn't about it.
    shown_catawba: str = Field(max_length=512)
    shown_english: str = Field(max_length=1024)
    form: str = Field("", max_length=512)
    english: str = Field("", max_length=1024)
    note: str = Field("", max_length=2000)


class AnswersIn(BaseModel):
    answers: List[AnswerIn] = Field(min_length=1, max_length=60)


@router.post("/answers")
def save_answers(body: AnswersIn, db: DbSession, user: RequireWorker):
    saved, skipped, spots = [], [], None
    for a in body.answers:
        row = db.get(PendingCatawbaLexicon, a.entry_id, with_for_update=True)
        if not row or row.status not in svc.WAITING or (row.catawba, row.english) != (a.shown_catawba, a.shown_english):
            skipped.append(a.entry_id)
            continue
        if a.verdict == "form" and not a.form.strip():
            raise HTTPException(status_code=400, detail="Pick or type the spelling before saving")
        loc = svc.location(row)
        spots = svc.same_print(db) if spots is None else spots
        options = svc.shuffled(row.id, svc.spellings(row, loc, svc.rivals_of(row, loc, spots)))
        if a.verdict == "form":
            saved += svc.settle(db, row, user, a.form, a.english, options=options, note=a.note)
        else:
            saved.append(svc.record(db, row, user, a.verdict, options=options, note=a.note))
    db.flush()
    if saved:
        write_audit(db, entity_type="catawba_answers", entity_id=saved[0].id, action="answer", user_id=user.id,
                    payload=[{"entry_id": s.entry_id, "verdict": s.verdict, "catawba": s.catawba, "english": s.english, "note": s.note} for s in saved])
    ids = [s.id for s in saved]
    db.commit()
    return {"saved": ids, "skipped": skipped, "duplicates": sum(s.verdict == "duplicate" for s in saved)}


class UndoIn(BaseModel):
    ids: List[str] = Field(min_length=1, max_length=60)


@router.post("/undo")
def undo_answers(body: UndoIn, db: DbSession, user: RequireWorker):
    undone = []
    for i in body.ids:
        a = db.get(CatawbaAnswer, i)
        if a and a.user_id == user.id and svc.undo(db, a):
            undone.append(a.entry_id)
            db.flush()
    if undone:
        write_audit(db, entity_type="catawba_answers", entity_id=body.ids[0], action="undo", user_id=user.id, payload=undone)
    db.commit()
    return {"undone": undone}


@router.get("/export")
def export_answers(db: DbSession, admin: RequireAdmin):
    """Every standing answer, for scripts/apply_catawba_answers.py and for the page reader's human-checked key."""
    rows = (db.query(CatawbaAnswer, User, SourceDocument).join(User, User.id == CatawbaAnswer.user_id)
            .outerjoin(SourceDocument, SourceDocument.id == CatawbaAnswer.source_document_id)
            .filter(CatawbaAnswer.undone_at.is_(None)).order_by(CatawbaAnswer.created_at))
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "answers": [{"id": a.id, "entry_id": a.entry_id, "staging_path": d.staging_path if d else None, "source": _source(d), "who": user_display_name(u),
                     "at": a.created_at.isoformat(), "verdict": a.verdict, "before": json.loads(a.before_json), "catawba": a.catawba,
                     "english": a.english, "options": json.loads(a.options_json) if a.options_json else [], "note": a.note} for a, u, d in rows],
    }
