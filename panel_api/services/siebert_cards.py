"""Frank Siebert's Catawba card file as a source in the dictionary, shown only to people who are signed in.

The words come from our typed readings in data/page_reread/siebert_notes_20261229/collected (scripts/load_siebert_cards.py puts them in
the database). They carry the status SIGNED_IN instead of "approved", so anything that asks for approved or waiting words
leaves them out: the public dictionary, the review queues and the bot.
"""
from __future__ import annotations

import json
import re
import unicodedata
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from panel_api.db import PendingCatawbaLexicon, SourceDocument
from panel_api.services.catawba_dialect import classify

SIGNED_IN = "signed_in"
CARD_FILE = "card_file"  # SourceDocument.source_type; its "pages" are cards (services/citation.py)
FOLDER = Path(__file__).resolve().parents[2] / "data/page_reread/siebert_notes_20261229/collected"
DOC_ID = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://diglib.amphilsoc.org/node/734373"))
FIRST_NODE = 734460  # card N is this plus N at the library
SOURCE = {
    "title": "Siebert 1941–51, Catawba Card File", "source_type": CARD_FILE, "content_language": "catawba", "status": "ready",
    "source_url": "https://diglib.amphilsoc.org/node/734373", "short_title": "Siebert", "year": "1941–51",
    "authors": json.dumps(["Siebert, Frank T."]), "pub_title": "Catawba Card File",
    "container_title": "Frank T. Siebert Papers, Mss.Ms.Coll.97", "publisher": "American Philosophical Society", "place": "Philadelphia",
}


def speaker(who: str) -> str:
    """Siebert's initials written out. Anything else on the card, such as another name or a year, stays as he wrote it."""
    who = re.sub(r"\bS\. ?B\.(?!\w)|\bSB\b\.?", "Sally Brown", who or "")
    return re.sub(r"\bB\. ?H\b\.?|\bBH\b\.?", "Bob Harris", who).strip()


def _cards() -> dict[int, dict]:
    """A card read again later replaces the earlier reading."""
    return {int(p["page"][5:]): p for f in sorted(FOLDER.glob("set*.json")) for p in json.loads(f.read_text(encoding="utf-8")) if p["page"].startswith("card_")}


def _about(n: int, page: dict) -> str:
    """What else the card says, shown when someone opens the citation."""
    out = [f"Card {n}." + (f" Speaker: {'; '.join(map(speaker, page['speakers']))}." if page.get("speakers") else "")]
    out += [f"{c.get('source') or 'Copied'}: {c['form']} {c.get('gloss') or ''}".strip() for c in page.get("copied", [])]
    return "\n".join(out + [s["text"] for s in page.get("statements", []) if not s.get("struck")])


def words() -> list[dict]:
    """One row for each form and meaning, with every card it stands on. Blank cards, tabs, book lists and the family tree have none."""
    found: dict[tuple[str, str], dict] = {}
    pages, out = _cards(), []
    for n, page in sorted(pages.items()):
        head = next((e["gloss"] for e in page["entries"] if e.get("gloss")), "")
        lines = [(e["form"], e.get("gloss") or head, e["speaker"], e.get("status")) for e in page["entries"] + page.get("sentences", [])]
        lines += [(v["form"], f"{head} [{v['person']}]" if v["person"] else head, "; ".join(page.get("speakers", [])), v.get("status")) for v in page.get("verb_forms", [])]
        for form, gloss, who, status in lines:
            form, gloss = (unicodedata.normalize("NFC", x).strip() for x in (form, gloss))
            form = re.sub(r'^" *', "", form)          # his ditto mark for the word above
            if form and gloss and '"' not in form:  # one inside a phrase can't be read on its own
                row = found.setdefault((form, gloss), {"cards": [], "who": [], "unsure": False})
                row["cards"] += [n] if n not in row["cards"] else []
                row["who"].append(speaker(who))
                row["unsure"] |= status == "unsure"
    for (form, gloss), x in found.items():
        first, who = x["cards"][0], " ".join(x["who"])
        sally, bob = "Sally" in who, "Bob" in who
        dialect, why = classify(form, gloss)
        if not dialect and sally and not bob:
            dialect, why = "saraw_speaker", "Told to Siebert by Sally Brown, who spoke mostly Saraw but used Esaw words too."
        elif not dialect and bob and not sally:
            dialect, why = "esaw", "Told to Siebert by Bob Harris, his Esaw speaker."
        about = "\n\n".join(_about(n, pages[n]) for n in x["cards"])
        out.append({
            "id": str(uuid.uuid5(uuid.UUID(DOC_ID), f"{form}|{gloss}")), "catawba": form, "english": gloss, "dialect": dialect, "dialect_why": why,
            "source_page": first, "source_url": f"https://diglib.amphilsoc.org/node/{FIRST_NODE + first}",
            "source_excerpt": ("We are not sure of this reading.\n" if x["unsure"] else "") + about,
        })
    return out


def load(db: Session) -> dict:
    """Make the database match the readings. Touches only this source's rows; the caller commits."""
    doc = db.get(SourceDocument, DOC_ID)
    if not doc:
        doc = SourceDocument(id=DOC_ID)
        db.add(doc)
    for k, v in SOURCE.items():
        setattr(doc, k, v)
    db.flush()
    have = {r.id: r for r in db.query(PendingCatawbaLexicon).filter_by(source_document_id=DOC_ID)}
    count = {"added": 0, "changed": 0, "removed": 0, "words": 0}
    for w in words():
        row = have.pop(w["id"], None)
        count["words"] += 1
        if row is None:
            db.add(PendingCatawbaLexicon(source_document_id=DOC_ID, status=SIGNED_IN, **w))
            count["added"] += 1
        elif any(getattr(row, k) != v for k, v in w.items()):
            for k, v in w.items():
                setattr(row, k, v)
            count["changed"] += 1
    for row in have.values():
        db.delete(row)
        count["removed"] += 1
    db.flush()
    return count
