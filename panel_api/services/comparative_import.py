"""Load the Comparative page: Rudes's word sets and the sounds they show.

The forms come from rudes_carter_seed.json (checked against the printed pages); comparative_page.json holds what the page says
about each set and the list of sounds. The engine reads the seed and the registry, never these tables."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from panel_api.db import CognateRuleExample, CognateSet, CorrespondenceRule
from woccon_reconstruction.comparative_utils import DEFAULT_COGNATES, load_cognate_sets, load_json

PAGE = DEFAULT_COGNATES.parent / "comparative_page.json"
FAINT = {"woccon_reconstituted": "Woccon form", "catawba_form": "Catawba form"}


def shown(form: str | None) -> str | None:
    """A form as the page shows it: ʔ for the glottal stop, which the seed keeps as '?'."""
    return form.strip().replace("?", "ʔ") if form and form.strip() else None


def page_sets(cognates_path: Path = DEFAULT_COGNATES, page_path: Path = PAGE) -> List[Dict[str, Any]]:
    page, rows = load_json(page_path), []
    for s in load_cognate_sets(cognates_path):
        if s["id"] in page["left_out"]:
            continue
        p = page["sets"][s["id"]]
        lawson = s.get("lawson_form_corrected") or s.get("lawson_form")
        notes = [p["remark"]] if p.get("remark") else []
        if p.get("faint"):
            notes.append(f"In our scan, the small marks on the {' and the '.join(FAINT[f] for f in p['faint'])} are hard to make out.")
        carter = [int(c.rsplit("_", 1)[1]) for c in s.get("carter_set_ids") or []]
        if carter:
            notes.append(f"Carter matched {'this word' if len(carter) == 1 else 'these words'} too (1980, set {', '.join(map(str, carter))}).")
        rows.append({
            "id": s["id"],
            "gloss": p.get("gloss") or s["gloss"],
            "lawson_form": p.get("printed") or lawson,
            "lawson_form_corrected": lawson if p.get("printed") else None,
            "lawson_gloss": s.get("lawson_gloss"),
            "woccon_reconstituted": shown(s.get("woccon_reconstituted")),
            "catawba_form": None if s["id"] in page["not_rudes"] else shown(s.get("catawba_form")),
            "catawba_dialect": p.get("dialect"),
            "proto_siouan": shown(s.get("proto_siouan")),
            "evidence_tier": s["evidence_tier"],
            "rudes_appendix": s["rudes_appendix"],
            "rudes_item": s["rudes_item"],
            "citation_short": s.get("citation_short"),
            "source_path": s.get("source_path"),
            "source_url": s.get("source_url"),
            "notes": " ".join(notes) or None,
        })
    return rows


def page_sounds(page_path: Path = PAGE) -> List[Dict[str, Any]]:
    """Each sound with its examples: [(set id, Woccon sound, Catawba sound)]."""
    out = []
    for s in load_json(page_path)["sounds"]:
        ex = [("rudes2000_app{}_{:03d}".format(*map(int, n.split("."))), w.lstrip("^"), c.lstrip("^")) for w, c, ids in s["sets"] for n in ids.split()]
        out.append({**s, "kind": "same" if s["woccon"] == s["catawba"] else "differs", "examples": ex})
    return out


def import_comparative_all(db: Session, *, cognates_path: Path = DEFAULT_COGNATES, page_path: Path = PAGE) -> Dict[str, Any]:
    """Replace what the page shows. Everything is read before anything is cleared."""
    sets, sounds = page_sets(cognates_path, page_path), page_sounds(page_path)
    for table in (CognateRuleExample, CognateSet, CorrespondenceRule):
        db.query(table).delete()
    db.flush()
    db.add_all(CognateSet(**s) for s in sets)
    db.add_all(
        CorrespondenceRule(
            id=s["id"], rule_kind=s["kind"], lhs=s["woccon"], rhs=s["catawba"], environment=s.get("where"),
            correspondence_status=s["status"], source=s["source"], provenance_text=s["text"],
        )
        for s in sounds
    )
    db.flush()
    db.add_all(
        CognateRuleExample(cognate_set_id=i, correspondence_rule_id=s["id"], alignment_json=json.dumps([{"w_span": w, "c_span": c}], ensure_ascii=False))
        for s in sounds
        for i, w, c in s["examples"]
    )
    db.flush()
    return {
        "correspondences": {"rules_imported": len(sounds)},
        "cognates": {"cognates_imported": len(sets), "rule_examples": sum(len(s["examples"]) for s in sounds)},
    }
