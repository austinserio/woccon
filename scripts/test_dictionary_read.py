#!/usr/bin/env python3
"""Taukchiray's dictionary: comparing the two readings of a page, and collecting its words with their collectors."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from page_reread.dictionary import collect, compare, credit, footnotes, held, judge, judged, merged, lines, pair, same, who  # noqa: E402

assert same("yų́yąk") == same("yų′yąk") and same("dáni·re") == same("da′ni·re")      # a tick over or just after its vowel
assert same("yąk") != same("yak") and same("ya·") != same("ya") and same("ya’") != same("ya‘") and same("hɑ") != same("ha")
assert same("wą′sa·?") == same("wą′sa·ʔ") and same("yųktci·′") == same("yųktci′·") and same("(SAW?)") == "(SAW?)"
assert credit("All from Speck, 1913- / 1944; continued—") == "Speck, 1913-1944" and credit("Gatschet, December 1881:") == "Gatschet, December 1881"
one = lines("HEAD BITE\nSRC Miller, 1835\nFORM bite | so |\nFORM he bit | mǫbe’ | mǫBAY’\nPARTS so = BITE\n")
two = lines("HEAD BITE\nSRC Miller, 1835\nFORM bite | so |\nFORM he bit | mębe’ | męBAY’\nPARTS so’ = BITE\n")
assert [ok for *_, ok in pair(one, two)] == [True, True, True, False, True]

run = Path(tempfile.mkdtemp())
text = "HEAD FISH\nWOCCON The Woccon for fish / is x.\nSRC Miller, 1835\nFORM | yee |\nSRC Speck, 1913- / 1944\nFORM fish, / or \"fish\" | yi· | yee\nPARTS yee = FISH\nFORM | %s | yee\nNOTE CONTINUED\nSEE compare: BASS\n"
for r, form in (("1", "yí"), ("2", "yį")):
    d = run / f"folder01_reader{r}" / "out"; d.mkdir(parents=True)
    (d / "01_001.txt").write_text(text % form, encoding="utf-8")
assert compare(run) == (10, 1, 1)
try:
    collect(run, run / "x.json"); raise AssertionError("a line without an answer must stop the collecting")
except SystemExit as e:
    assert "01_001 7" in str(e)
(run / "settled.json").write_text(json.dumps({"01_001": {"7": "FORM | yį | yee ?"}}), encoding="utf-8")
assert compare(run) == (10, 0, 0)
(pg,) = collect(run, run / "x.json")
assert pg["woccon"] == ["The Woccon for fish is x."] and pg["see"] == ["compare: BASS"]      # Woccon never lands among the Catawba forms
a, b, c = pg["entries"]
assert (a["collector"], a["english"], a["form"]) == ("Miller, 1835", "", "yee")               # no English carried over from another collector
assert b["parts"] == [["yee", "FISH"]] and b["english"] == 'fish, or "fish"'
assert c["form"] == "yį" and c["status"] == "unsure" and c["english"] == b["english"] and c["collector"] == "Speck, 1913-1944"

assert lines("RED [scribble]\nRED dog") == [("RED", ["dog"])]
swap = pair(lines("NOTE Blair says two away from ten.\nFORM a | b | c"), lines("FORM a | b | c\nNOTE Blair says two away from ten"))
assert len(swap) == 2 and all(ok for *_, ok in swap)                                         # a remark in another place is the same remark
(run / "settled.json").unlink()
(run / "folder01_reader1" / "pages").mkdir(); (run / "folder01_reader1" / "pages" / "01_001.jpg").write_bytes(b"x")
assert judge(run, "01") == 1 and "yí" in (run / "judge01" / "ASK.txt").read_text(encoding="utf-8")
(run / "judge01" / "ANSWERS.txt").write_text("1. FORM | yį | yee\n", encoding="utf-8")
assert judged(run) == 1 and compare(run) == (10, 0, 0) and collect(run, run / "x.json")[0]["entries"][2]["form"] == "yį"
one = lambda page, form, eng: {"page": page, "heading": "FISH", "entries": [{"english": eng, "form": form, "respelling": "yee", "collector": "Speck, 1913-1944", "who": "Speck", "status": "two_readings"}]}
pg = one("01_001", "yi′ *", "fish▲ (small)"); pg["entries"][0].update(respelling="yee• yee", notes=["(* heard only once)"]); pg["see"] = ["• compare: SHARK", "▲compare: EEL"]
assert [footnotes(pg)["entries"][0][k] for k in ("form", "respelling", "english", "footnotes")] == ["yi′", "yee yee", "fish (small)", ["heard only once", "compare: SHARK", "compare: EEL"]]
assert merged([pg])[0]["footnotes"][0] == "heard only once" and footnotes(one("01_001", "yo•", "fish"))["entries"][0]["form"] == "yo•"    # no footnote: the mark stays
got = merged([one("01_001", "yí", "fish"), one("01_002", "yi′", "a fish"), one("01_003", "yį́", "fish")])
assert [w["pages"] for w in got] == [["01_001", "01_002"], ["01_003"]] and got[0]["english"] == ["fish", "a fish"]    # a photocopy counts once; a hook is a difference
assert [who(x) for x in ("Speck, 1913-1944", "1881", "Gatchet, December 1884", "Barton, 1798 (probably plagiarized from Thomas Jefferson)", "Swanton & Speck, 1923", "")] == ["Speck", "Gatschet", "Gatschet", "Barton", "Speck & Swanton", ""]
(run / "staging").mkdir(); (run / "staging" / "Catawba Language_Shea.pdf.json").write_text(json.dumps({"catawba_entries": [{"catawba": "yí·"}]}), encoding="utf-8")
assert [w["held"] for w in held([{"form": "yį́"}, {"form": "yas"}], run / "staging")] == [["Shea"], []]    # marks are ignored: it says where to look
print("ok")
