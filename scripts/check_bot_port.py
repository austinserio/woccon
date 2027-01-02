"""Check that the Cloudflare offline bot (cloudflare/bot.js) answers like the Python bot.

    python scripts/check_bot_port.py --bot-json OUT/assets/_copy/bot.json

Runs the real Python reply path (WocconAssistant + the fact-check wrapper, messenger
pronunciation) on a set of questions, with the model replaced by scripted answers that
exercise each guard (invented words, misclassification, vocabulary lists, retrieval markers,
lesson markers, speculation, diacritics). Then runs the same cases through bot.js under node
and compares: the messages sent to the model, the model settings, and the final reply.
Needs the app's database (DATABASE_URL) and node.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import types
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

QUESTIONS = [
    "What is the Woccon word for fox?", "how do you say dog", "word for water", "how do you say hello",
    "what is the word for cat in woccon", "How would you say thank you?", "translate fire into woccon",
    "what does tauh-he mean", "What does roosome mean?", "meaning of zimbaloo", "what's yi in english",
    "Tell me about the Woccon language", "What are the suffixes in Woccon?", "explain woccon grammar",
    "what words are there for animals", "list some kinship words", "hi", "asdf qwerty", "fire?",
    "Give me a lesson", "I'd like to start a vocabulary lesson", "yes", "Who was John Lawson?",
    "Is Woccon related to Catawba?", "how do you count to three",
    "how do I say dog", "how do you say one", "word for acorns", "How would you say owl in Woccon?",
    "dog", "what does wa mean", "how do you say dog and computer", "word for undressed", "word for skin, please", "how do you say give it to me",
    "word for wampum", "word for dog in Catawba", "what is gender in woccon", "what does that mean", "what does hannatockor mean", "word for your",
    "word for afraid", "how do you say are you afraid", "how do you say I love you", "how do you say it\u2019s raining", "word for her",
    "what does yaubyuh mean", "how do you say our language", "word for man", "how do you say how old are you",
]
RAWS = [
    "{lookup_form} is the documented word.",
    "The Woccon word for that is Zimbalu.",
    "Woccon is an Algonquian language spoken on the coast.",
    "Woccon is not Algonquian; it is Eastern Siouan.",
    "Here are some words:\n1. **Dapa** - wild animal\n2. tauh-he - dog\n3. Fox - Yuh-weet\n\nThat's the list.",
    "LEXICON LOOKUP: English \"dog\" = Woccon \"tauh-he\" | source: community word list\n[Community] Woccon: tauh-he | English: dog | POS: noun\nThe word is tauh-he.",
    "LESSON_START:vocab Let's practise!",
    "**LESSON_START:grammar** Sure.",
    "It might be related to other words, possibly from the coast.",
    "The Woccon language used a cedilla on some letters.",
    "The sound system has a soft c and nasal vowels.",
    "Woccon grammar has suffixes. The pronunciation follows Lawson's spelling.",
    "",
    "Woccon has a suffix pattern -re that marks verbs.",
    "In Woccon, 'Yaukiwa' means a thing.",
    "Say 'yes' to begin a quick quiz!",
]
PRON_QUESTIONS = [
    "how do you pronounce dog", "How is tonne pronounced?", "pronunciation of roosome", "pronounce fox",
    "how to pronounce Tauh-he in Woccon", "what is the pronunciation for water", "how do you pronounce zzzz",
    "How do I pronounce one?", "pronunciation of yi",
]


def python_cases(bot: dict) -> list[dict]:
    import messenger_pronunciation as mp
    import woccon_llama_integration as wli
    from panel_api.db import get_session_factory, init_db
    from panel_api.services.language_snapshot import build_language_snapshot
    from woccon_orthographic_validator import FactualGuardRailIntegration

    init_db()
    db = get_session_factory()()
    try:
        dictionary, rules = build_language_snapshot(db)
    finally:
        db.close()

    a = object.__new__(wli.WocconAssistant)
    a.dictionary, a.rules, a.ctx_turns, a.sessions = dictionary, rules, 6, {}
    a.model = "llama3:8b"
    a.default_model_params = {
        "temperature": 0.3, "top_p": 0.9, "repeat_penalty": 1.1, "seed": 42, "num_predict": 1000,
        "stop": ["User:", "Human:", "Q:", "Question:"], "frequency_penalty": 0.2, "presence_penalty": 0.1,
    }
    a.documented_words, a.chunks = a._build_rag_corpus()
    FactualGuardRailIntegration(
        dict_path="woccon_language/dictionary.json", rules_path="woccon_language/rules.json"
    ).enhance_assistant(a)

    cases = []
    n = 0
    # Every meaning and every spelling is asked for once; the questions above are tried with every scripted answer.
    every = [f"word for {e['english']}" for e in dictionary["lexicon"]] + [f"what does {e['woccon']} mean" for e in dictionary["lexicon"]]
    for q in QUESTIONS + every:
        lookup = a._lexicon_lookup(q)
        form = lookup["entries"][0]["woccon"] if lookup and lookup["entries"] else "tauh-he"
        for raw in RAWS if q in QUESTIONS else RAWS[:1]:
            raw = raw.replace("{lookup_form}", form)
            calls = []

            def fake(model, messages, options=None, _raw=raw):
                calls.append({"messages": messages, "options": options})
                return {"message": {"content": _raw}}

            wli.llm_chat = fake
            n += 1
            reply = a.reply(f"u{n}", q)
            clip = mp.word_question_audio(dictionary.get("lexicon", []), q, reply)
            cases.append({"kind": "reply", "q": q, "raw": raw, "py_reply": reply,
                          "py_calls": calls, "py_lesson": reply.startswith("\U0001f4da Starting"),
                          "py_clip": clip["audio_url"] if clip else None})

    lexicon = dictionary.get("lexicon", [])
    for q in PRON_QUESTIONS:
        target = mp.parse_pronunciation_query(q)
        r = mp.resolve_pronunciation_response(lexicon, target) if target else None
        cases.append({
            "kind": "pron", "q": q, "py_target": target,
            "py_text": mp.format_pronunciation_text(r) if r else None,
            "py_variants": mp.format_variants_followup(r) if r else None,
            "py_audio": r.get("audio_url") if r else None,
        })
    for q in ["variants", "Other spellings", "PRON_VARIANTS", "show variants!", "variant"]:
        cases.append({"kind": "variant", "q": q, "py": mp.parse_variant_followup(q)})
    return cases


NODE = r"""
import fs from "node:fs";
import * as b from "%BOT%";
const bot = b.prepare(JSON.parse(fs.readFileSync(process.argv[2], "utf8")),
  JSON.parse(fs.readFileSync(process.argv[2].replace(/bot\.json$/, "bot-pron.json"), "utf8")));
const cases = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const out = [];
for (const c of cases) {
  if (c.kind === "reply") {
    const calls = [];
    const llm = async (messages, options) => { calls.push({ messages, options }); return c.raw; };
    const r = await b.reply(bot, c.q, [], llm);
    const clip = b.wordQuestionAudio(bot, c.q, c.py_reply);
    out.push({ reply: r.lesson ? null : r.text, lesson: Boolean(r.lesson), calls, clip: clip ? clip.audio_url : null });
  } else if (c.kind === "pron") {
    const target = b.parsePronunciationQuery(c.q);
    const r = target ? b.resolvePronunciation(bot, target) : null;
    out.push({ target, text: r ? b.formatPronunciationText(r) : null, variants: r ? b.formatVariantsFollowup(r) : null, audio: r ? r.audio_url : null });
  } else {
    out.push({ v: b.parseVariantFollowup(c.q) });
  }
}
console.log(JSON.stringify(out));
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot-json", required=True)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    bot = json.loads(Path(args.bot_json).read_text(encoding="utf-8"))
    cases = python_cases(bot)
    with tempfile.TemporaryDirectory() as td:
        cf = Path(td) / "cases.json"
        cf.write_text(json.dumps(cases), encoding="utf-8")
        script = Path(td) / "run.mjs"
        script.write_text(NODE.replace("%BOT%", (ROOT / "cloudflare" / "bot.js").as_uri()), encoding="utf-8")
        res = subprocess.run(["node", str(script), args.bot_json, str(cf)], capture_output=True, text=True)
        if res.returncode:
            print(res.stderr)
            return 1
        js = json.loads(res.stdout)

    bad = 0
    for c, j in zip(cases, js):
        problems = []
        if c["kind"] == "reply":
            if c["py_lesson"] != j["lesson"]:
                problems.append(f"lesson: py={c['py_lesson']} js={j['lesson']}")
            elif not c["py_lesson"] and c["py_reply"] != j["reply"]:
                problems.append(f"reply:\n     py={c['py_reply']!r}\n     js={j['reply']!r}")
            if c["py_clip"] != j["clip"]:
                problems.append(f"word-question clip: py={c['py_clip']!r} js={j['clip']!r}")
            pc, jc = c["py_calls"], j["calls"]
            if len(pc) != len(jc):
                problems.append(f"model calls: py={len(pc)} js={len(jc)}")
            for x, y in zip(pc, jc):
                if x["messages"] != y["messages"]:
                    for i, (mx, my) in enumerate(zip(x["messages"], y["messages"])):
                        if mx != my:
                            problems.append(f"prompt message {i} differs ({mx['role']}): py {len(mx['content'])} chars, js {len(my['content'])} chars")
                            break
                    else:
                        problems.append("prompt message count differs")
                keys = ("temperature", "num_predict", "stop")
                if {k: x["options"].get(k) for k in keys} != {k: y["options"].get(k) for k in keys}:
                    problems.append("model settings differ")
        elif c["kind"] == "pron":
            for k_py, k_js in (("py_target", "target"), ("py_text", "text"), ("py_variants", "variants"), ("py_audio", "audio")):
                if c[k_py] != j[k_js]:
                    problems.append(f"{k_js}:\n     py={c[k_py]!r}\n     js={j[k_js]!r}")
        elif c["py"] != j["v"]:
            problems.append(f"variant follow-up: py={c['py']} js={j['v']}")
        if problems:
            bad += 1
            label = c["q"] + (f"  | raw={c['raw'][:40]!r}" if c["kind"] == "reply" else "")
            print(f"DIFF {label}")
            for p in problems[: (10 if args.verbose else 2)]:
                print("   ", p)
    print(f"checked {len(cases)} cases: {len(cases) - bad} same, {bad} different")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
