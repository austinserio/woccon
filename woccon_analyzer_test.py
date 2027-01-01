#!/usr/bin/env python3
"""Checks that the word analyzer follows the reviewed rules (woccon_language/rule_corrections/).

    python woccon_analyzer_test.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from woccon_morphological_analyzer import WocconMorphologicalAnalyzer  # noqa: E402

RULES = json.loads((ROOT / "woccon_language/rules.json").read_text(encoding="utf-8"))
UNIFIED = json.loads((ROOT / "woccon_language/rules_unified.json").read_text(encoding="utf-8"))

# word, meaning, roots expected, affixes expected
WORDS = [
    ("yawowa", "rain", ["ya-"], []),
    ("wawawa", "snow", [], []),
    ("wattape", "gourd/bottle", [], []),
    ("wattapi", "star", [], []),
    ("tauh-he", "dog", [], []),
    ("yauh-he", "Indians", [], []),
    ("yauh", "path", [], []),
    ("yau", "fire", [], []),
    ("rooyaukitte", "breeches", ["roo-"], []),
    ("roo-iune", "blankets", ["roo-"], []),
    ("rooe-pu", "hoe", ["roo-"], []),
    ("kuwá·re·", "he kills it", [], ["-re"]),
]
MODES = [("kuwá·re·", "independent"), ("iktá·ʔ", "participial"), ("ni ku·ʔrá·te·", "imperative"), ("katé·ne", "interrogative"), ("rooyaukitte", "unknown")]
# Claims the review rejected. They must not come back in either rules file.
REJECTED = ["container prefix", "star vessel", "path, way", "cloth, hide", "manufactured or processed", "partial_quinary",
            "productive morpheme meaning 'cloth", "chewathi", "ddwasa", "sakuwT", "[kka]", "additive connec", "any inherited or borrowed",
            "kitkilare", "ĩsap", "ĩtu tira", "kã:re", "wã:re", "tẽ:ne", "Add -pea"]


def main():
    an, bad = WocconMorphologicalAnalyzer(RULES), []

    def check(what, got, want):
        ok = got == want
        print("PASS" if ok else "FAIL", what, "" if ok else f"got {got}, want {want}")
        bad.append(what) if not ok else None

    for word, meaning, roots, affixes in WORDS:
        a = an.analyze_word(word, meaning)
        check(f"{word} ({meaning}) roots", [r["root"] for r in a["roots"] if r["confidence"] != "low"], roots)
        check(f"{word} ({meaning}) affixes", [x["form"] for x in a["affixes"]], affixes)
    for word, mode in MODES:
        check(f"{word} mode", an.identify_inflectional_mode(word)["mode"], mode)
    check("snow is not claimed as reduplication", (an.detect_reduplication("wawawa") or {}).get("confidence"), "low")
    pairs = {(x["Woccon"], x["Catawba"]) for x in RULES["phonology"]["sound_correspondences"]["Woccon_to_Catawba"]}
    check("no h:s or ś:s, a·:į present", (("h", "s") in pairs, ("ś", "s") in pairs, ("a·", "į") in pairs), (False, False, True))
    check("no š or ś in Woccon", [c["grapheme"] for c in RULES["phonology"]["consonantal_phonemes"] if c["grapheme"] in "šś"], [])
    for name, doc in (("rules.json", RULES), ("rules_unified.json", UNIFIED)):
        texts = {k: v for k, v in doc.items() if k != "community_cultural_notes"}
        for k in ("community_grammar_notes", "community_pronunciation_notes"):
            if k in texts:
                texts[k] = [n["text"] for n in texts[k]]
        blob = json.dumps(texts, ensure_ascii=False)
        check(f"{name} has no rejected claim", [r for r in REJECTED if r in blob], [])
    check("rules_unified.json base equals rules.json", [k for k in RULES if UNIFIED.get(k) != RULES[k]], [])
    print("\nall passed" if not bad else f"\n{len(bad)} FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
