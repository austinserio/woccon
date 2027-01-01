"""Readable names for sources whose stored title is only a file name (woccon_language/source_names.json)."""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Optional

from panel_api.db import SourceDocument

NAMES = Path(__file__).resolve().parents[2] / "woccon_language/source_names.json"


def _bare(name: Optional[str]) -> str:
    """'Catawba Language/Speck-CatawbaTexts-1934.pdf' -> 'speckcatawbatexts1934'."""
    stem = re.sub(r"(\.(pdf|json|docx|txt))+$", "", (name or "").split("/")[-1], flags=re.I)
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^(catawba language[_ ])+", "", stem, flags=re.I).lower())


@functools.lru_cache(None)
def _names() -> dict:
    return {_bare(k): v for k, v in json.loads(NAMES.read_text(encoding="utf-8"))["sources"].items()}


def _surnames(n: dict) -> str:
    who = [a.split(",")[0] for a in n["authors"]]
    return who[0] if len(who) == 1 else " and ".join(who) if len(who) == 2 else f"{who[0]} et al."


def display_name(path: Optional[str]) -> Optional[str]:
    """'Speck 1934, Catawba Texts' for a source's file name or path; None if it isn't listed."""
    n = _names().get(_bare(path))
    return f"{_surnames(n)} {n['year']}, {n['title']}" if n else None


def apply_source_name(doc: SourceDocument, path: Optional[str]) -> None:
    """Fill in the title and citation fields. Anything a person has typed stays."""
    key = _bare(path)
    n = _names().get(key)
    if not n:
        return
    machine = lambda v: not v or _bare(v) == key
    if machine(doc.title):
        doc.title = display_name(path)
    if machine(doc.short_title) or re.fullmatch(r"\w+ " + n["year"], doc.short_title):
        doc.short_title = _surnames(n)
    if machine(doc.pub_title):
        doc.pub_title = n["title"]
    doc.authors = doc.authors or json.dumps(n["authors"], ensure_ascii=False)
    doc.year = doc.year or n["year"]
    doc.container_title = doc.container_title or n.get("in")
