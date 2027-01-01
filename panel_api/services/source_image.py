"""Cut the page-image strip a Catawba entry was read from, so reviewers can compare print and text.

The location comes from the page re-reading (``pending_catawba_lexicon.source_image``: page plus the
strip's position as fractions of the page) and from ``word``, the box around the word itself
(``scripts/locate_entries.py``). With a word box the picture opens zoomed in on the word, outlined in
blue like the review sheets (``page_reread/review_page.py``). Pictures are rendered from the source PDF on demand and
cached under ``data/strip_cache``. When the PDF is not on this machine, it is fetched once from Drive
(service account) by the document's ``drive_file_id``.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, Optional

from panel_api.db import PendingCatawbaLexicon, SourceDocument
from panel_api.services.document_files import resolve_pdf_path

log = logging.getLogger(__name__)
_REPO_ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = _REPO_ROOT / "data" / "strip_cache"
DPI = 250
WORD_VIEW_POINTS = 170  # width of the zoomed view on the page, about 2.4 inches: a word and its neighbours
BOX_BLUE = (27 / 255, 63 / 255, 209 / 255)


class SourceImageUnavailable(Exception):
    pass


def locator_for(row: PendingCatawbaLexicon) -> Optional[Dict]:
    if row.source_image:
        try:
            loc = json.loads(row.source_image)
            if loc.get("page"):
                return loc
        except ValueError:
            pass
    if row.source_page:
        return {"page": int(row.source_page), "strip": None, "y0": 0.0, "y1": 1.0, "x0": 0.0, "x1": 1.0}
    return None


def widen(loc: Dict, context: int) -> Dict:
    """context=0: the strip; 1: plus half a strip above/below; 2: plus a whole strip; 3: whole page."""
    if context >= 3 or loc.get("strip") is None:
        return {**loc, "y0": 0.0, "y1": 1.0}
    h = float(loc["y1"]) - float(loc["y0"])
    pad = h * (0.5 * context)
    return {**loc, "y0": max(0.0, float(loc["y0"]) - pad), "y1": min(1.0, float(loc["y1"]) + pad)}


def word_boxes(loc: Dict) -> list:
    """The word's box, and one for each piece carried onto the next line."""
    return [loc["word"], *(loc.get("word_rest") or [])]


def word_view(loc: Dict, context: int, width: float, height: float) -> Dict:
    """The part of the page to show around the word. context=0: zoomed in on it, with the line above and
    below; 1: the lines around it, full width; 2: a larger piece of the page; 3: the whole page."""
    x0, y0, x1, y1 = (pick(float(b[i]) for b in word_boxes(loc)) for i, pick in enumerate((min, min, max, max)))
    if context >= 3:
        return {**loc, "x0": 0.0, "x1": 1.0, "y0": 0.0, "y1": 1.0}
    line = max(float(loc["word"][3]) - float(loc["word"][1]), 7 / height)
    if context == 0:
        half = max((x1 - x0) / 2 * 1.25, WORD_VIEW_POINTS / 2 / width, 5 * line * height / width)
        half = min(half, 0.5)
        mid = min(max((x0 + x1) / 2, half), 1 - half)
        left, right, pad = mid - half, mid + half, 1.7 * line
    else:
        left, right, pad = 0.0, 1.0, (5 if context == 1 else 12) * line
    return {**loc, "x0": left, "x1": right, "y0": max(0.0, y0 - pad), "y1": min(1.0, y1 + pad)}


def tight_views(loc: Dict, width: float, height: float) -> list:
    """The word alone, as large as it will go, and one more view for each piece carried onto the next line."""
    out = []
    for x0, y0, x1, y1 in word_boxes(loc):
        line = max(y1 - y0, 7 / height)
        half = min(max((x1 - x0) / 2 + 9 / width, 32 / width), 0.5)
        mid = min(max((x0 + x1) / 2, half), 1 - half)
        out.append({"x0": mid - half, "x1": mid + half, "y0": max(0.0, y0 - 0.55 * line), "y1": min(1.0, y1 + 0.55 * line)})
    return out


def _stack(pixmaps: list):
    """Pictures of a word's pieces, one under the other on white."""
    import fitz

    gap = 14
    whole = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, max(p.width for p in pixmaps), sum(p.height + gap for p in pixmaps) - gap))
    whole.clear_with(255)
    y = 0
    for p in pixmaps:
        p.set_origin(0, y)
        whole.copy(p, p.irect)
        y += p.height + gap
    return whole


def _pdf_for(doc: SourceDocument) -> Path:
    path = resolve_pdf_path(doc)
    if path:
        return path
    drive_id = getattr(doc, "drive_file_id", None)
    if not drive_id:
        raise SourceImageUnavailable("The source PDF is not available on this server.")
    cached = CACHE_DIR / "pdf" / f"{drive_id}.pdf"
    if cached.is_file():
        return cached
    try:
        from drive_ingest import _build_drive_service, _get_credentials, fetch_pdf_bytes

        data = fetch_pdf_bytes(_build_drive_service(_get_credentials()), drive_id)
    except Exception as e:  # credentials missing, no access, not a PDF
        log.warning("Could not fetch PDF %s from Drive: %s", drive_id, e)
        raise SourceImageUnavailable("The source PDF is not on this server and could not be fetched from Drive.") from e
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(data)
    return cached


def render_strip(db, row: PendingCatawbaLexicon, context: int = 0, tight: bool = False) -> Path:
    """`tight` shows the word alone; it needs a word box, and falls back to the usual view without one."""
    loc = locator_for(row)
    if not loc:
        raise SourceImageUnavailable("No page location is recorded for this entry.")
    doc = db.get(SourceDocument, row.source_document_id) if row.source_document_id else None
    if doc is None:
        raise SourceImageUnavailable("This entry has no source document.")
    import fitz

    word = loc.get("word")
    pdf_path = _pdf_for(doc)
    pdf = fitz.open(pdf_path)
    pno = int(loc["page"]) - 1
    if not 0 <= pno < len(pdf):
        raise SourceImageUnavailable(f"Page {loc['page']} is outside the PDF ({len(pdf)} pages).")
    page = pdf[pno]
    r = page.rect
    views = tight_views(loc, r.width, r.height) if word and tight else None
    loc = word_view(loc, context, r.width, r.height) if word else widen(loc, context)
    dpi = min(600, int(1500 * 72 / (r.width * (loc["x1"] - loc["x0"])))) if word and context == 0 else DPI
    mark = "_w" + "_".join(f"{float(v):.4f}" for b in word_boxes(loc) for v in b) if word else ""
    key = f"tight{mark}_p{int(loc['page']):03d}.png" if views else f"p{int(loc['page']):03d}_{float(loc['y0']):.4f}_{float(loc['y1']):.4f}_{float(loc.get('x0', 0)):.3f}_{float(loc.get('x1', 1)):.3f}{mark}_{dpi}.png"
    out = CACHE_DIR / doc.id / key
    if out.is_file():
        return out
    clip = fitz.Rect(r.width * float(loc.get("x0", 0)), r.height * float(loc["y0"]),
                     r.width * float(loc.get("x1", 1)), r.height * float(loc["y1"]))
    if word:
        # Drawn on the opened copy only; the PDF on disk is never written.
        line = (float(word[3]) - float(word[1])) * r.height
        for b in word_boxes(loc):
            box = fitz.Rect(r.width * b[0], r.height * b[1], r.width * b[2], r.height * b[3])
            box = (box + (-0.18 * line, -0.1 * line, 0.18 * line, 0.1 * line)) & r
            page.draw_rect(box * page.derotation_matrix, color=BOX_BLUE, width=max(0.8, 0.09 * line))
    out.parent.mkdir(parents=True, exist_ok=True)
    if views:
        dpi = min(600, int(1000 * 72 / (r.width * max(v["x1"] - v["x0"] for v in views))))
        _stack([page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False,
                                clip=fitz.Rect(r.width * v["x0"], r.height * v["y0"], r.width * v["x1"], r.height * v["y1"]))
                for v in views]).save(str(out))
        return out
    page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), clip=clip, alpha=False).save(str(out))
    return out
