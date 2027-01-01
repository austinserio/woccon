#!/usr/bin/env python3
"""Guard rails against invented Woccon words.

1. Plain word questions ("word for X", "what does X mean") are answered from the dictionary, each word with its own
   source, and never reach the model.
2. Questions that do reach it carry what was looked up, including "NOT documented" when there is no entry.
3. Replies that present an undocumented form as Woccon are replaced.

No LLM or models are loaded. Run: python scripts/test_word_guard.py
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from woccon_llama_integration import (  # noqa: E402
    WocconAssistant,
    extract_claimed_forms,
    extract_meaning_request,
    strip_internal_markers,
    extract_word_request,
)

failures = 0


def check(ok, label):
    global failures
    failures += not ok
    print(("PASS" if ok else "FAIL"), label)


def assistant():
    d = json.loads((ROOT / "woccon_language/dictionary_unified.json").read_text())
    r = json.loads((ROOT / "woccon_language/rules_unified.json").read_text())
    a = SimpleNamespace(dictionary=d, rules=r)
    a.documented_words, a.chunks = WocconAssistant._build_rag_corpus(a)
    a._verify_classification = lambda t: t
    return a


A = assistant()


def lookup(q):
    return WocconAssistant._lexicon_lookup(A, q)


def answer(q):
    found = lookup(q)
    return found and found["answer"]


def guard(reply):
    return WocconAssistant._verify_word_claims_only(A, reply)


# -- which messages count as word requests
for q, want in [
    ("what is the woccon word for fox", "fox"),
    ("What's the Woccon word for fox?", "fox"),
    ("how do you say fox in woccon", "fox"),
    ("what is fox in woccon", "fox"),
    ("translate water into woccon", "water"),
    ("is there a word for computer", "computer"),
    ("what are the suffixes in woccon", None),
    ("tell me about woccon grammar", None),
    ("what does hannatockore mean", None),
    ("hello", None),
]:
    got = extract_word_request(q)
    check(got == want, f"request {q!r} -> {got!r}")

# -- meaning questions
for q, want in [
    ("what does hannatockore mean", "hannatockore"),
    ("What does 'tauh-he' mean?", "tauh-he"),
    ("meaning of ejau", "ejau"),
    ("what is the word for fox", None),
]:
    got = extract_meaning_request(q)
    check(got == want, f"meaning request {q!r} -> {got!r}")

# -- the lookup the model sees
L = lookup("what is the woccon word for fox")
check(L and any("tauh-he" in c for c in L["context"]), f"fox lookup in context: {L and L['context']}")
L = lookup("what is the woccon word for computer")
check(L and not L["entries"] and "NO documented" in L["context"][0], "computer lookup says not documented")
L = lookup("what is the woccon word for undressed")
check(L and not L["entries"] and any("teep" in c.lower() for c in L["context"]), "partial lookup lists teep")
L = lookup("what does hannatockore mean")
check(L and L["entries"] and "fox-skin" in L["entries"][0]["english"].lower(), "hannatockore -> fox-skin")
L = lookup("what does zimbaloo mean")
check(L and not L["entries"] and "NOT a documented" in L["context"][0], "unknown form flagged")
check(lookup("tell me about woccon grammar") is None, "non-word question has no lookup")

# -- plain word questions are answered from the dictionary, each word with its own source
dog = answer("How do you say dog?")
first = dog.split("\n\n")[0]
check("**Tauh-he**" in first and "taw-hay" in first and "English-Woccon" in first, f"dog: {first!r}")
check(not any(x in dog for x in ("Taus-se", "tauntsee", "Lawson")), "only the corrected form is given, without older spellings")
for asked, form in (("bear skin", "Ounka"), ("raccoon skin", "Auher"), ("squirrel skin", "Yehau"), ("bear", "nomme"), ("horse", "yenwetoa")):
    check(f"is **{form}**" in answer(f"word for {asked}"), f"{asked}: English-Woccon's spelling {form}")
old = answer("what does Taus-se mean")
check("dog" in old and "The form to use is **Tauh-he**" in old, "an older spelling is explained, with the form to use")
for q in ("dog", "Dog?", "how to say dog in the Woccon language", "What's dog in Woccon?", "word for dog, please", "how do you say a dog? thanks"):
    check((answer(q) or "").startswith("The Woccon word for \u201cdog\u201d is **Tauh-he**"), f"asked another way: {q!r}")
check("fox-skin" in answer("what does hannatockore mean").lower(), "a meaning is answered")
both = answer("what does tauh-he mean")
check("dog" in both and "fox" in both, "a word with two meanings gives both")
check("teep" in answer("word for undressed").lower(), "a part match lists the entries that include it")
check("teep" in answer("word for skins") and "hard" not in (answer("word for heavy") or "").split("**")[0], "plurals and shared glosses")
check(answer("how do you say give it to me").count("mothei") == 1, "a gloss made only of small words is found")
two = answer("how do you say dog and computer")
check("Tauh-he" in two and "don\u2019t find a Woccon word for \u201ccomputer\u201d" in two, "two words are answered one by one")
check("don\u2019t find" in answer("what is the word for computer"), "a word that isn't recorded is said to be missing")
r = "There's no documented Woccon word for computer; it's a modern concept."
check(guard(r) == r, "honest 'not documented' reply is kept")
check(guard("The Woccon word for computer is tekko-wah.") != "The Woccon word for computer is tekko-wah.", "invented word is caught")

# -- open questions still go to the model
for q in ("tell me about dogs", "what does that mean", "what does zimbaloo mean", "word for dog in Catawba", "name for the Woccon people",
          "how do you say it", "what is gender in woccon", "hello", "good", "yes", "tell me about woccon grammar", "how do you say thank you" * 9):
    check(not answer(q), f"left to the model: {q[:40]!r}")

# -- the model isn't shown older spellings of a word English-Woccon has
entries = [c for c in A.chunks if "Woccon: " in c and "| English: dog |" in c.replace("Dog", "dog")]
check(len(entries) == 1 and "Tauh-he" in entries[0] and "Source: the community's English-Woccon list" in entries[0], f"one entry for dog: {entries}")
check(any("coosauk" in c for c in A.chunks), "words only another source has are still shown")

# -- every gloss can be asked for, and no answer credits a list the entry doesn't cite
from word_answers import source_of  # noqa: E402

lex = A.dictionary["lexicon"]
for e in lex:
    found = lookup(f"what is the word for {e['english']}")
    if not found or not found["entries"]:
        continue
    said = found["answer"]
    top = found["entries"][0]
    cites = {source_of(top)[1]}
    line = next(x for x in said.split("\n") if x.startswith("Listed in:"))
    named = {n for n in {source_of(x)[1] for x in lex} if n in line}
    if named != cites or f"**{top['woccon']}**" not in said:
        check(False, f"{e['english']!r} credits {named}, cites {cites}")
check(True, "sources checked for every gloss")

# -- invented forms in model replies are caught, documented ones pass
bad = [
    "According to the documented Woccon vocabulary by John Lawson, the word for 'fox' is Yuh-weet.",
    "Lawson's word list gives the Woccon word \"zimbaloo\" for fox.",
    "Unfortunately the list is short, but the word for fox is **Yuh-weet**.",
    "'Fox' in Woccon is yuhweet.",
]
good = [
    "The documented Woccon word for 'fox' is tauh-he (community word list).",
    "The word for three is nam mee.",
    "The word for fox is not documented in Lawson's list.",
    "Woccon is Eastern Siouan (Coastal Catawban branch), most closely related to Catawba.",
]
for r in bad:
    out = guard(r)
    check(out != r and "don't have" in out, f"caught: {r[:60]!r} (claimed {extract_claimed_forms(r)})")
for r in good:
    check(guard(r) == r, f"kept: {r[:60]!r} (claimed {extract_claimed_forms(r)})")

# -- refusals may name the asked form; vocabulary lists lose invented items
q = "what does zimbaloo mean"
r = "\u201czimbaloo\u201d is not a documented Woccon word, so I can't give a meaning for it."
check(WocconAssistant._verify_word_claims_only(A, r, question=q) == r, "refusal naming the asked form is kept")
r = 'The Woccon word "zimbaloo" means fox.'
check(WocconAssistant._verify_word_claims_only(A, r, question=q) != r, "claim about the asked form is still caught")
q = "what words are there for animals?"
r = ("Here are some Woccon words for animals:\n\n1. **Tauh-he** - Fox\n2. **D\u00e1pa** - (Wild) animal\n"
     "3. **Hannatockore** - Fox-skin\n4. **Tocco** - possibly bear\n\nAsk me about any of them.")
out = WocconAssistant._verify_word_claims_only(A, r, question=q)
check("Tauh-he" in out and "Hannatockore" in out, "documented list items kept")
check("D\u00e1pa" not in out and "Tocco" not in out and "left out 2 items" in out, f"invented list items dropped: {out!r}")
r = "Woccon grammar has:\n1. **Suffixes** - added to roots\n2. **Prefixes** - mark person"
check(WocconAssistant._verify_word_claims_only(A, r, question="tell me about woccon grammar") == r,
      "lists in non-vocabulary answers are left alone")

# -- internal markers never reach users
r = 'LEXICON LOOKUP: there is NO documented Woccon word for "mother".\n\n1. **Fox**: tauh-he [Community]'
out = strip_internal_markers(r)
check("LEXICON" not in out and "[Community]" not in out and "tauh-he" in out, f"markers stripped: {out!r}")

r = ('LEXICON LOOKUP\nWoccon: tauh-he | English: fox | POS: noun | Topic: animals\n\n'
     'English "swan" = Woccon "atter" | source: Lawson 1709\nThe Woccon word for "fox" is "tauh-he".')
out = strip_internal_markers(r)
check(out == 'The Woccon word for "fox" is "tauh-he".', f"copied context lines stripped: {out!r}")

print("all passed" if not failures else f"{failures} failed")
sys.exit(1 if failures else 0)
