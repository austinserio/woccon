#!/usr/bin/env python3
"""Checks scripts/apply_catawba_corrections.py with made-up words."""
import sys
from pathlib import Path
from types import SimpleNamespace as Row

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_catawba_corrections import carry  # noqa: E402


def row(form, gloss, status="approved", page=1, seen=None):
    return Row(catawba=form, english=gloss, status=status, verification_status=seen, catawba_prev=None, source_image='{"page": %d, "word": [0.1]}' % page,
               source_page=page, source_page_end=None, source_excerpt=None, source_chunk_index=None)


def entry(form, gloss, *was, page=1, **more):
    return {"catawba": form, "english": gloss, "source_image": {"page": page, "word": [0.2]}, "source_page": page,
            "corrections": [{"from": w, "to": form} for w in was], **more}


def forms(rows, double):
    return [(r.catawba, r.status) for r in rows if r not in double]


# an approved word gets its new spelling and stays approved; the old one is kept
r = row("zola", "moon"); changed, double, _ = carry([r], [entry("zolɑ", "moon", "zola")])
assert (r.catawba, r.status, r.catawba_prev, double) == ("zolɑ", "approved", "zola", []) and changed[0][1:] == ("zola", "moon")
assert carry([r], [entry("zolɑ", "moon", "zola")]) == ([], [], [])                                            # again changes nothing
# still printed that way on another page: keeps its spelling, and cites that page
r = row("zola", "moon"); two = [entry("zolɑ", "moon", "zola"), entry("zola", "moon", page=2)]
assert carry([r], two) == ([], [], [r]) and (r.catawba, r.source_page) == ("zola", 2) and carry([r], two) == ([], [], [])
# two places corrected differently: the one on the page of its picture
r = row("zola", "moon", page=2); carry([r], [entry("zolɑ", "moon", "zola"), entry("zo·la", "moon", "zola", page=2)]); assert r.catawba == "zo·la"
# the newest correction counts, not an older one of another place
r = row("zola", "moon"); carry([r], [entry("zol", "moon", "zola", "zo"), entry("zolɑ", "moon", "zola", page=2)]); assert r.catawba == "zolɑ"
# the sync ran first and added the corrected word as waiting: one approved word is left
rows = [row("zolɑ", "moon", "pending"), row("zola", "moon")]; _, double, _ = carry(rows, [entry("zolɑ", "moon", "zola")]); assert forms(rows, double) == [("zolɑ", "approved")]
# two approved spellings become one
rows = [row("zola", "moon"), row("zolä", "moon")]; _, double, _ = carry(rows, [entry("zolɑ", "moon", "zola"), entry("zolɑ", "moon", "zolä")]); assert forms(rows, double) == [("zolɑ", "approved")]
# a rejected word never takes an approved one with it
rows = [row("zola", "moon", "rejected"), row("zolɑ", "moon")]; assert carry(rows, [entry("zolɑ", "moon", "zola")]) == ([], [], [])
# a person's check outranks the file; a word the file never had is left alone
rows = [row("zola", "moon", seen="reviewed"), row("other", "moon")]; assert carry(rows, [entry("zolɑ", "moon", "zola")]) == ([], [], [])
# meanings, and corrections carried from the panel
r = row("zola", "mon"); carry([r], [entry("zolɑ", "moon", "zola", meaning_corrections=[{"from": "mon", "to": "moon"}])]); assert (r.catawba, r.english) == ("zolɑ", "moon")
r = row("zola", "mon"); carry([r], [{**entry("zolɑ", "moon"), "corrections": [{"catawba": {"from": "zola", "to": "zolɑ"}, "english": {"from": "mon", "to": "moon"}}]}]); assert r.english == "moon"
print("carrying corrections to the panel: ok")
