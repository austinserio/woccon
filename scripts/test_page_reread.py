#!/usr/bin/env python3
"""Tests for the page re-reading workflow (page_reread/). No network, no model calls.

    python scripts/test_page_reread.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from page_reread.apply import apply_matches, check_staging_panel_agree, decide  # noqa: E402
from page_reread.grade import grade_double_read, grade_key, load_key  # noqa: E402
from page_reread.match import Matcher, match_entries, summarize  # noqa: E402
from page_reread.notation import load_sheet  # noqa: E402
from page_reread.prompt import build_reader_prompt  # noqa: E402
from page_reread.readings import Readings  # noqa: E402

FAILS = 0


def check(cond: bool, label: str) -> None:
    global FAILS
    print(("PASS  " if cond else "FAIL  ") + label)
    FAILS += not cond


def test_notation() -> None:
    s = load_sheet("speck1934")
    check(s.clean("hawapą''hǝre") == "hawapą''həre", "ǝ (U+01DD) folds to ə (U+0259)")
    check(s.clean("ka'tʿhere") == "ka'tʿhere", "clean keeps real marks")
    # Speck's key (p. xvi): a as in father and alpha as in sun are two letters
    check(s.clean("ha'nɑ") == "ha'nɑ" and s.letters("ha'nɑ") != s.letters("ha'na"), "alpha stays apart from a")
    check(s.clean("ha'nα") == "ha'nɑ", "Greek α (U+03B1) is typed ɑ (U+0251)")
    check(s.clean("i·'pa") == "i'·pa", "tick/dot order is normalized")
    check(s.letters("sənų'tcwi'·həre") == s.letters("sənu'tcwi'həre"), "letters() ignores marks")
    check(s.letters("ka'tʿhere") == s.letters("ka't'here"), "ʿ is a mark, not a letter")
    check(s.markclass("ya’p") == s.markclass("ya'p"), "apostrophe styles of the stress tick compare as one class")
    # Speck's key (p. xvi-xvii): ʾ is the glottal stop, never a second stress tick
    check(s.markclass("tuka'ʼehę'ʼ") != s.markclass("tuka''ehę''"), "glottal stop is not a second stress tick")
    check(s.clean("tuka'ʼehę'ʼ") == "tuka'ʾehę'ʾ", "ʼ folds to the glottal-stop sign ʾ")
    check(s.verbatim_in("nú·ne·ʔ", "C nú·ne·ʔ 'blanket'"), "verbatim_in finds an exact copy")
    check(not s.verbatim_in("nu ne ?", "C nú·ne·ʔ 'blanket'"), "verbatim_in rejects a retyped form")
    check(s.same_apart_from_apostrophe_style("wi’ya", "wi'ya"), "curly vs straight apostrophe is style only")
    p = build_reader_prompt(s)
    check("U+0259" in p and "[?]" in p and "1934 book of Catawba texts" in p, "reader prompt carries the sheet")


def _readings(pages: dict) -> Readings:
    r = Readings(load_sheet("speck1934"))
    for p, text in pages.items():
        r.add(p, text)
    return r


def test_match() -> None:
    r = _readings({
        10: "kus     wąsa'     ki'tʿhere     hinų'rəre\ncorn    he said   break         stole him\nitus  itu's\npot   pot",
        11: "yą'tci·we   tukase'   ba'ksęhę'' nu'yą\nwent        pot       big        it is",
    })
    m = Matcher(r)
    def status(form, page=10):
        return m.match_entry({"catawba": form, "english": "x", "source_page": page})
    check(status("kus")["status"] == "unchanged", "identical form -> unchanged")
    check(status("wasa'")["status"] == "marks_differ" and status("wasa'")["proposed"] == "wąsa'", "lost nasal hook -> reading's form")
    check(status("ki’t’here")["status"] == "marks_differ", "’ for ʿ -> marks_differ")
    check(status("hinu'rære")["status"] == "letters_differ" and status("hinu'rære")["proposed"] == "hinų'rəre",
          "legacy æ->ə error is found and fixed")
    check(status("ya'tci'we", 11)["proposed"] == "yą'tci·we", "neighbouring page is searched")
    check(status("zzzzqx")["status"] == "not_found", "absent word -> not_found")
    check(status("hinu'rare")["status"] in ("fuzzy", "marks_differ", "letters_differ"), "near word is not dropped")
    ph = status("ba'ksehe'' nu'ya", 11)
    check(ph["proposed"] == "ba'ksęhę'' nu'yą", "multi-word form matched as a phrase")
    v = status("itus")
    check(v["status"].endswith("+variants") and set(v["variants_on_page"]) == {"itus", "itu's"},
          "same letters with different marks on the page -> +variants")
    s = summarize(match_entries(r, [{"catawba": "kus", "english": "corn", "source_page": 10}]))
    check(s.get("unchanged") == 1, "summarize counts statuses")


def test_decide() -> None:
    base = {"stored": "wasa'", "proposed": "wąsa'", "found_page": 10, "variants_on_page": []}
    check(decide({**base, "status": "marks_differ"})[:2] == ("wąsa'", False), "confident -> applied, not queued")
    check(decide({**base, "status": "marks_differ+variants", "variants_on_page": ["a", "b"]})[1] is True, "variants -> queued")
    check(decide({**base, "status": "fuzzy"})[:2] == ("wasa'", True), "fuzzy -> form kept, queued")
    check(decide({**base, "status": "not_found", "proposed": None})[:2] == ("wasa'", True), "not_found -> form kept, queued")


def test_apply_swap_safe() -> None:
    """Two entries that swap spellings must not capture each other's panel rows."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from panel_api.db import Base, PendingCatawbaLexicon, SourceDocument

    with tempfile.TemporaryDirectory() as td:
        staging = Path(td) / "speck.json"
        entries = [{"catawba": "itu's", "english": "pot"}, {"catawba": "itus", "english": "pot"},
                   {"catawba": "wasa'", "english": "he said"}, {"catawba": "zzz", "english": "x"}]
        staging.write_text(json.dumps({"catawba_entries": entries}, indent=2), encoding="utf-8")
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        sess = sessionmaker(bind=engine)()
        doc = SourceDocument(title="t", source_type="pdf", staging_path=str(staging), status="ready")
        sess.add(doc)
        sess.flush()
        for e in entries:
            sess.add(PendingCatawbaLexicon(source_document_id=doc.id, catawba=e["catawba"], english=e["english"],
                                           pos="noun", status="approved"))
        sess.add(PendingCatawbaLexicon(source_document_id=doc.id, catawba="wasa'", english="he said", pos="noun",
                                       status="approved"))  # duplicate panel row
        sess.commit()
        matches = [
            {"index": 0, "stored": "itu's", "status": "unchanged+variants", "proposed": "itus", "found_page": 46, "variants_on_page": ["itu's", "itus"]},
            {"index": 1, "stored": "itus", "status": "unchanged+variants", "proposed": "itu's", "found_page": 46, "variants_on_page": ["itu's", "itus"]},
            {"index": 2, "stored": "wasa'", "status": "marks_differ", "proposed": "wąsa'", "found_page": 10, "variants_on_page": []},
            {"index": 3, "stored": "zzz", "status": "not_found", "proposed": None, "found_page": None, "variants_on_page": []},
        ]
        res = apply_matches(staging, matches, "test", session=sess)
        agree = check_staging_panel_agree(staging, sess)
        check(agree["equal"], f"staging and panel keys agree after a spelling swap ({agree})")
        rows = sess.query(PendingCatawbaLexicon).all()
        check(sorted(r.catawba for r in rows if r.english == "pot") == ["itu's", "itus"], "swapped pair keeps one row each")
        check(all(r.catawba == "wąsa'" and r.status == "approved" for r in rows if r.english == "he said"),
              "confident fix updates duplicate rows too and keeps status")
        zz = next(r for r in rows if r.english == "x")
        check(zz.status == "pending" and zz.reviewer_notes, "not_found row is queued with a note")
        data = json.loads(staging.read_text())["catawba_entries"]
        check(data[2]["catawba"] == "wąsa'" and data[2]["catawba_prev"] == "wasa'" and data[2]["verification"]["status"] == "verified",
              "staging keeps the previous form and a verification record")
        check(res["panel"].get("duplicate_rows_followed") == 1, "duplicate row counted")


def test_grade() -> None:
    r = _readings({13: "kaya'ʼra   mosa'pəde"})
    with tempfile.TemporaryDirectory() as td:
        kp = Path(td) / "key.json"
        kp.write_text(json.dumps([{"page": "PDF 13 / printed 13", "printed_catawba": "kaya''ra (note)"},
                                  {"page": 13, "printed": "mosa'pəde"}, {"page": 13, "printed": "absent"}]))
        key = load_key(kp)
        g = grade_key(r, key)
        # kaya''ra (key) vs kaya'ʼra (reading): a double tick is not stress + glottal stop
        check(len(key) == 3 and g["exact_markclass"] == 1 and g["letters"] == 2, f"key grading ({g['exact_markclass']}/{g['n']})")
    a = _readings({5: "yą'tci·we  ka'tʿhere"})
    b = _readings({5: "yą'tci·we  ka'there"})
    d = grade_double_read(a, b)
    check(d["agree"] == 1 and d["total"] == 2, "double read counts identical marked words")


def test_review_fields() -> None:
    """apply writes image locations + reviewer choices; a reviewer edit is written back to staging."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from panel_api.db import Base, PendingCatawbaLexicon, SourceDocument
    from panel_api.services.staging_sync import import_catawba_pending_rows, write_back_catawba_edit

    r = _readings({})
    r.add(10, "kus     wąsa'\ncorn    he said", strip=2)
    r.add(10, "itus  itu's\npot   pot", strip=4)
    with tempfile.TemporaryDirectory() as td:
        staging = Path(td) / "src.json"
        entries = [{"catawba": "wasa'", "english": "he said", "source_page": 10},
                   {"catawba": "itus", "english": "pot", "source_page": 10},
                   {"catawba": "kuz", "english": "corn", "source_page": 10}]
        staging.write_text(json.dumps({"catawba_entries": entries}, indent=2), encoding="utf-8")
        matches = match_entries(r, entries)
        check(matches[0]["source_image"]["strip"] == 2 and matches[0]["source_image"]["line"] == 0,
              "match records the strip and line a reading came from")
        check(abs(matches[0]["source_image"]["y0"] - (2 / 6 - 0.03)) < 1e-3, "strip geometry is page fractions")
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        sess = sessionmaker(bind=engine)()
        doc = SourceDocument(title="t", source_type="pdf", staging_path=str(staging), status="ready")
        sess.add(doc)
        sess.flush()
        for e in entries:
            sess.add(PendingCatawbaLexicon(source_document_id=doc.id, catawba=e["catawba"], english=e["english"], pos="noun", status="approved"))
        sess.commit()
        apply_matches(staging, matches, "test", session=sess)
        rows = {x.english: x for x in sess.query(PendingCatawbaLexicon)}
        img = json.loads(rows["pot"].source_image)
        check([v["form"] for v in img.get("variants", [])] == ["itu's", "itus"], "variant choices are stored with the image")
        check(rows["he said"].catawba_prev == "wasa'" and rows["he said"].verification_status == "verified", "row gets previous form and status")
        data = json.loads(staging.read_text())["catawba_entries"]
        check(data[0]["source_image"]["page"] == 10, "staging entry gets the image location")
        # reviewer edits the form: staging must follow, so the next sync neither deletes nor duplicates
        row = rows["pot"]
        old = row.catawba
        row.catawba = "itu's"
        sess.commit()
        check(write_back_catawba_edit(doc, old, "pot", "itu's", "pot", reviewer="r@x"), "edit is written back to staging")
        data = json.loads(staging.read_text())
        check(data["catawba_entries"][1]["catawba"] == "itu's" and data["catawba_entries"][1]["verification"]["status"] == "reviewed",
              "staging entry carries the reviewed form")
        import_catawba_pending_rows(sess, doc, data)
        sess.commit()
        pots = [x for x in sess.query(PendingCatawbaLexicon) if x.english == "pot"]
        check(len(pots) == 1 and pots[0].catawba == "itu's", "staging sync after an edit keeps one row with the edited form")


def test_image_endpoint() -> None:
    """When the local panel DB and the Speck PDF are present, the endpoint returns the strip."""
    import os
    import types
    db_path = ROOT / "data/woccon.db"
    if not db_path.is_file():
        print("SKIP  image endpoint (no local panel DB)")
        return
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from panel_api.db import PendingCatawbaLexicon, get_session_factory
    from panel_api.deps import get_current_user
    from panel_api.router import api_router

    row = get_session_factory()().query(PendingCatawbaLexicon).filter(PendingCatawbaLexicon.source_image.isnot(None)).first()
    if row is None:
        print("SKIP  image endpoint (no rows with image locations)")
        return
    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[get_current_user] = lambda: types.SimpleNamespace(id="t", email="t@local", role="admin", is_active=True)
    resp = TestClient(app).get(f"/api/pending/catawba/{row.id}/source-image")
    if resp.status_code == 404 and "not available" in resp.text:
        print("SKIP  image endpoint (source PDF not on this machine)")
        return
    check(resp.status_code == 200 and resp.headers["content-type"] == "image/png", "source-image endpoint returns a PNG strip")


def test_word_boxes() -> None:
    """A transcription and its print give each word a box, and the panel's picture opens on it."""
    import tempfile
    import types

    import fitz

    from page_reread import word_boxes as W
    from panel_api.services import source_image as SI
    from scripts.apply_word_boxes import located

    doc = fitz.open()
    page = doc.new_page(width=400, height=500)
    x, at = 60, {}
    for t in ("tus", "patki", "kusa", "wide"):
        page.insert_text((x, 200), t, fontsize=14)
        at[t] = (x / 400, (x + fitz.get_text_length(t, fontsize=14)) / 400)
        x += 70
    for t, gx in (("pot", 60), ("big", 130), ("corn", 200), ("deer", 270)):
        page.insert_text((gx, 222), t, fontsize=14)
    ink, lines = W.page_ink(page), W.page_lines(page)
    check(W.letters("kį'·ʔ sə") == "kise", "letters drops marks that a poor text layer loses")
    boxes, miss = W.cut_line(ink, [0.1, 185 / 500, 0.9, 205 / 500], ["tus", "patkį'", "kusą", "wide"])
    check(miss < 0.3 and all(abs(b[0] - at[t][0]) < 0.01 and abs(b[2] - at[t][1]) < 0.01 for b, t in zip(boxes, at)),
          "a line's ink is cut into its words")
    cut = [at["patki"][0] + 0.02, 185 / 500, at["patki"][1] - 0.02, 205 / 500]
    grown = W.grow(ink, cut)
    check(abs(grown[0] - at["patki"][0]) < 0.01 and abs(grown[2] - at["patki"][1]) < 0.01, "a box that cuts through a word is moved out to its ends")
    strip = W.Strip("tus  patkį'  kusą'  wide\npot  big  corn  deer", [0, 0.3, 1, 0.5], lines, ink)
    hit = strip.find("patkį'", 0, "big")
    check(hit["box"] and abs(hit["box"][0] - at["patki"][0]) < 0.01 and hit["read"] == "patkį'", "a marked word is found by its place in the line")

    img = located({"page": 1, "strip": 2, "line": 0, "y0": 0.3, "y1": 0.5, "x0": 0, "x1": 1}, 1, hit["box"])
    check(img["strip"] == 2 and len(img["word"]) == 4, "the word box is added beside the strip")
    check(located(img, 7, hit["box"])["strip"] is None, "a strip on another page is dropped")
    near, far = SI.word_view(img, 0, 400, 500), SI.word_view(img, 3, 400, 500)
    check(near["x0"] < hit["box"][0] and near["x1"] > hit["box"][2] and near["x1"] - near["x0"] < 0.6, "the first view is zoomed in on the word")
    check((far["x0"], far["y0"], far["x1"], far["y1"]) == (0.0, 0.0, 1.0, 1.0), "the last view is the whole page")
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "t.pdf"
        doc.save(pdf)
        before, keep = pdf.read_bytes(), (SI.CACHE_DIR, SI._pdf_for)
        SI.CACHE_DIR, SI._pdf_for = Path(d) / "cache", lambda _: pdf
        try:
            row = types.SimpleNamespace(source_image=json.dumps(img), source_page=None, source_document_id="d")
            pix = fitz.Pixmap(str(SI.render_strip(types.SimpleNamespace(get=lambda *a: types.SimpleNamespace(id="d")), row, 0)))
        finally:
            SI.CACHE_DIR, SI._pdf_for = keep
        check(pix.width > 1000 and any(pix.pixel(i, pix.height // 2)[2] > 150 > pix.pixel(i, pix.height // 2)[0] for i in range(pix.width)),
              "the picture is large and the word is outlined in blue")
        check(pdf.read_bytes() == before, "the source PDF is not changed")


def test_review_page() -> None:
    import tempfile
    from PIL import Image, ImageDraw
    from page_reread.review_page import build, find_word, option_runs, read_answers, shuffled

    check([c for c, d in option_runs(["kā́ni", "káni"])[0] if d] == ["ā́"], "options: only the differing letter is flagged")
    check(shuffled("a", ["x", "y"]) == shuffled("a", ["y", "x"]), "options: order doesn't depend on which reader wrote it")
    check(len({shuffled(str(i), ["x", "y"])[0] for i in range(20)}) == 2, "options: order varies between words")
    with tempfile.TemporaryDirectory() as td:
        im = Image.new("RGB", (700, 160), "white")
        d = ImageDraw.Draw(im)
        for x0, x1 in ((40, 90), (96, 150), (220, 224), (232, 290), (296, 350), (420, 500)):  # "ab (cd ef": bracket at 220
            d.rectangle((x0, 60, x1, 100), fill="black")
        png = str(Path(td) / "s.png")
        im.save(png)
        box, sure = find_word(png, "ab (cd ef", "cd", 0, 1)
        check(sure and box[0] == 232 and box[2] == 350, f"find_word: right word, bracket trimmed ({box}, {sure})")
        spec = {"title": "T", "search": "S", "heading": "H", "intro": "I </script>", "key": "k",
                "questions": [{"title": "Q", "tip": "t", "items": [{"id": "a", "image": png, "box": box, "options": ["x", "y"]}]}],
                "scan": {"title": "S", "tip": "t", "groups": [{"key": "g", "title": "G", "items": [
                    {"id": i, "image": png, "box": box, "text": "z"} for i in "bc"]}]}}
        build(spec, Path(td) / "out")
        html = (Path(td) / "out/index.html").read_text()
        check("__" not in html.replace("__proto__", "") and "I </script>" not in html, "build: template filled, text escaped")
        got = read_answers(spec, [{"id": "a", "data": {"pick": 1, "form": "y"}}, {"id": "c", "data": {"wrong": True}},
                                  {"id": "all-g", "data": {"seen": True}}])
        check([got[i]["status"] for i in "abc"] == ["chosen", "confirmed", "wrong"] and got["a"]["printed"] == "y", "answers read back")


def test_reading_corrections() -> None:
    import tempfile
    from scripts.apply_reading_corrections import apply_run, correct

    fix = lambda a, b, line=None: {"strip": "p001_0", "set": 1, "line": line, "from": a, "to": b, "source": "t"}
    text = "yén k'ré, many\n\nyak'ré k'ré k'ré-x\n"
    new, bad = correct(text, [fix("k'ré", "k’ré")])
    check(new == "yén k’ré, many\n\nyak'ré k’ré k'ré-x\n" and not bad, "corrections: whole words only, layout kept")
    new, bad = correct(text, [fix("k'ré", "k’ré", 1), fix("zzz", "z")])
    check(new.startswith("yén k'ré,") and "yak'ré k’ré" in new and len(bad) == 1, "corrections: one line only; a miss is reported")
    with tempfile.TemporaryDirectory() as td:
        run = Path(td)
        (run / "r1/out").mkdir(parents=True)
        (run / "r1/out/p001_0.txt").write_text(text, encoding="utf-8")
        (run / "manifest.json").write_text(json.dumps({"readers": [{"set": 1, "folder": str(run / "r1")}]}))
        (run / "corrections.json").write_text(json.dumps([fix("k'ré", "k’ré")]))
        apply_run(run)
        once = (run / "r1/out/p001_0.txt").read_text(encoding="utf-8")
        res = apply_run(run)
        check(once == (run / "r1/out/p001_0.txt").read_text(encoding="utf-8") != text and not res["missed"]
              and (run / "r1/out_raw/p001_0.txt").read_text(encoding="utf-8") == text, "corrections: repeatable, raw reading kept")
    g = load_sheet("gatschet1900")
    check(g.markclass("k’ré") != g.markclass("k'ré") and g.letters("k’ré") == "kre", "Gatschet: curled mark kept apart from the tick")
    check(load_sheet("siebert1945").clean("tʻa") == load_sheet("siebert1945").clean("t‘a"), "Siebert: one code for the turned comma")


def test_broken_marks() -> None:
    from page_reread.broken_marks import hooks, native_strips, settle

    check(hooks("wį́ta[?]?") == ["hook", "?"] and hooks("*tá·si") == ["plain", "plain"], "hook state per vowel, doubt kept")
    a = {"p1": "C ta[?]si 'dog' wá[?]na yą[?]pe", "p2": "C tąsi and *tá·si W; wą́na", "p3": "wána"}
    b = {"p1": "C ta[?]si 'dog' wą́na yą[?]pe", "p2": "C tąsi and *tá·si W; wą́na", "p3": "wána"}
    rows = {r["a"]: r for r in settle(a, b)["rows"]}
    check(rows["ta[?]si"]["verdict"] == "hook", "a clear printing elsewhere settles a doubtful hook")
    check(rows["ta[?]si"]["elsewhere"] == ["p2: tąsi"], "a starred Woccon form does not vouch for a Catawba one")
    check(rows["wá[?]na"]["verdict"] == "conflict", "an author's two spellings go to a person")
    check(rows["yą[?]pe"]["verdict"] == "none" and len(rows) == 3, "no evidence stays open; clear marks are left alone")

    import fitz
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        im = Image.new("1", (200, 400), 1)
        im.putpixel((50, 100), 0)  # a one-pixel speck, all that is left of a hook
        im.save(Path(td) / "s.png")
        doc = fitz.open()
        doc.new_page(width=72, height=144).insert_image(fitz.Rect(0, 0, 72, 144), filename=str(Path(td) / "s.png"))
        strips = [i for _, i in native_strips(doc, 0, strips=2, overlap=0)]
    check([i.size for i in strips] == [(400, 400)] * 2, "native strips keep the scan's own pixels, doubled")
    check(strips[0].getcolors() == [(4, 0), (159996, 255)], "a one-pixel speck survives, with no grey added")


def test_drop_cut() -> None:
    """Training lines from Shea: a cut-off line at the strip's edge must not slide every line onto its neighbour's picture."""
    from scripts.export_training_lines import drop_cut
    text = ["[cut]", "one", "two", "[?] [cut]"]
    line1, line2 = (70, 105), (165, 200)
    check(drop_cut(text, [(0, 13), line1, line2], 300) == text[:3], "sliver kept at the top only: the bottom [cut] goes")
    check(drop_cut(text, [line1, line2, (288, 300)], 300) == text[1:], "sliver kept at the bottom only: the top [cut] goes")
    check(drop_cut(text, [line1, line2], 300) == ["one", "two"], "no sliver kept: both [cut] lines go")
    check(drop_cut(text, [(0, 13), line1, line2, (288, 300)], 300) == text, "slivers kept at both edges: nothing goes")
    check(drop_cut(text[:3] + ["go slow [cut]"], [(0, 13), line1, line2], 300) == text[:3], "a cut line the reader guessed at goes too")


def test_line_bands_ends() -> None:
    """Specks one or two rows tall used to send line_bands round forever, taking more memory each time."""
    import signal

    import numpy as np
    from page_reread.marks import line_bands

    def stop(*_):
        raise TimeoutError

    ink = np.zeros((60, 100), bool)
    for top, tall in ((5, 1), (15, 1), (25, 1), (35, 2), (45, 3)):
        ink[top:top + tall, 10:60] = True
    old = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, 1)   # short: a runaway loop fills memory fast
    try:
        got = line_bands(ink)
    except TimeoutError:
        got = None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)
    check(got is not None, "line_bands ends on specks one or two rows tall")
    check(bool(got) and all(b > a for a, b in got) and sum(b - a for a, b in got) == 8, "line_bands keeps every inked row, with no empty band")


def test_speck_regression() -> None:
    """When the Dec 2026 Speck run is on disk, the code must reproduce the applied staging file."""
    run = ROOT / "data/page_reread/speck1934_2026-12-20"
    before = ROOT / "data/backups/speck_staging_before_reread_20261220.json"
    applied = ROOT / "woccon_language/catawba_staging/Catawba Language_Speck-CatawbaTexts-1934.pdf.json"
    if not (run.is_dir() and before.is_file()):
        print("SKIP  Speck regression (run data not on this machine)")
        return
    from page_reread.notation import load_sheet_file
    from page_reread.readings import load_readings
    # The Dec 20 run used the sheet as it was then (before Speck's symbol key was read).
    sheet = load_sheet_file(ROOT / "page_reread/sheets/archive/speck1934_2026-12-20.json")
    matches = match_entries(load_readings(run, sheet), json.loads(before.read_text())["catawba_entries"])
    cur = json.loads(applied.read_text())["catawba_entries"]
    # Later mark corrections (scripts/speck_mark_corrections.py) keep the form they replaced: compare that one.
    form = lambda e: e["corrections"][0]["from"] if e.get("corrections") else e["catawba"]
    # Each later check (apply_speck_word_check.py, apply_catawba_word_check.py) keeps the one it replaced under "was".
    was = lambda v: was(v["was"]) if v.get("was") else v
    same = sum(form(cur[m["index"]]) == decide(m)[0] and was(cur[m["index"]]["verification"])["status"] == decide(m)[3] for m in matches)
    check(same == len(matches) == 1557, f"Speck regression: {same}/{len(matches)} entries reproduced")


def test_card_speakers():
    import json, tempfile
    from page_reread import cards
    text = "HEAD ké·yu· = paddle, oar\nFORM ké·yu· = paddle {Bob Harris '46}\nFORM ke·yú·ʔhire· {SB '51}\nHEAD čígne[struck: ·] = child\nFORM [struck: wįtą́[?]re·] = mouse\nWHO SB '46\nWHO BH '46\n"
    with tempfile.TemporaryDirectory() as d:
        for r in (1, 2):
            out = Path(d, f"set01_reader{r}", "out"); out.mkdir(parents=True)
            (out / "card_0187.txt").write_text(text, encoding="utf-8")
        Path(d, "settled.json").write_text("{}")
        check(cards.compare(d) == (7, 0), "cards: a speaker beside a form reads the same for both readers")
        pg = cards.collect(d, Path(d, "o.json"))[0]
    check([(e["speaker"], e["speaker_of"], e["gloss"]) for e in pg["entries"]] == [("SB '46; BH '46", "card", "paddle, oar"), ("Bob Harris '46", "form", "paddle"), ("SB '46; BH '46", "card", "child")],
          "cards: a form with its own speaker keeps it, the rest take the card's")
    check(pg["verb_forms"][0]["speaker"] == "SB '51", "cards: a verb form keeps its own speaker")
    check(pg["entries"][-1]["form"] == "čígne" and len(pg["struck"]) == 2, "cards: a crossed-out letter goes, the rest of the word stays; a crossed-out word goes")


if __name__ == "__main__":
    for t in (test_notation, test_match, test_decide, test_apply_swap_safe, test_review_fields, test_grade, test_image_endpoint, test_word_boxes, test_review_page, test_reading_corrections, test_broken_marks, test_drop_cut, test_line_bands_ends, test_card_speakers, test_speck_regression):
        print(f"-- {t.__name__}")
        t()
    print("\nAll page_reread checks passed." if not FAILS else f"\n{FAILS} check(s) FAILED")
    sys.exit(1 if FAILS else 0)
