#!/usr/bin/env python3
"""The web chat (/api/chat) answers like Messenger, keeps visitors apart, holds its limits and logs nothing they type.

Runs the real app on this machine with a stand-in for the language model. With --serve PORT it stays up, for trying the
page by hand (build the panel first).
"""
import contextlib
import io
import json
import logging
import os
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


class StandIn(BaseHTTPRequestHandler):
    """Speaks like the Azure service. `reply` is what the model says; `asked` is what it was sent."""

    reply, pause, asked = "Woccon was recorded by John Lawson in 1709.", 0.0, []

    def do_POST(self):
        StandIn.asked.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
        time.sleep(StandIn.pause)
        body = json.dumps({"choices": [{"message": {"content": StandIn.reply}}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


model = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
threading.Thread(target=model.serve_forever, daemon=True).start()
os.environ.update(
    LOCAL_LLM="false",
    FOUNDRY_ENDPOINT=f"http://127.0.0.1:{model.server_port}/services.ai.azure.com",
    FOUNDRY_API_KEY="test",
    CHAT_TIMEOUT_SECONDS="10",
    ALLOW_ANTHROPIC_FALLBACK="false",
    WOCCON_LANGUAGE_SOURCE="json",
    ENABLE_TYPING_INDICATORS="true",
    PUBLIC_WEBHOOK_BASE_URL="https://example.org",
    DATABASE_URL="sqlite://",
)
for name in ("ANTHROPIC_API_KEY", "FOUNDRY_BACKUP_ENDPOINT", "PAGE_ACCESS_TOKEN"):
    os.environ[name] = ""

import requests  # noqa: E402
import uvicorn  # noqa: E402

import app as site  # noqa: E402
import web_chat  # noqa: E402
from bot_worker import BUSY_MESSAGE  # noqa: E402


class NoFacebook:
    def __getattr__(self, name):
        raise AssertionError(f"the web chat must never use Facebook ({name})")


def test_limits():
    clock = [1000.0]
    os.environ["WEB_CHAT_DAILY_LIMIT"] = "50"
    lim = web_chat.Limits(now=lambda: clock[0])

    def refused(who):
        try:
            lim.spend(who)
        except web_chat.TooMany as e:
            return str(e)

    assert [refused("a") for _ in range(web_chat.PER_MINUTE)] == [None] * web_chat.PER_MINUTE
    assert refused("a") == web_chat.TOO_FAST and refused("b") is None
    clock[0] += 61
    assert refused("a") is None, "a minute later they can go on"
    while not (why := refused(f"other{len(lim._all)}")):
        pass
    assert why == web_chat.DAY_FULL and len(lim._all) == 50
    clock[0] += 86400
    assert refused("a") is None and len(lim._by_address) == 1, "a new day, and old addresses are forgotten"
    os.environ["WEB_CHAT_DAILY_LIMIT"] = "100000"

    assert lim.touch("one") == [] and lim.touch("two") == []
    clock[0] += web_chat.FORGET_AFTER
    assert lim.touch("three") == ["one", "two"]
    assert sum(len(lim.touch(f"c{i}")) for i in range(web_chat.KEEP_AT_MOST)) == 1

    same = {web_chat.visitor({"cf-connecting-ip": a}, None) for a in ("2001:db8:1:2::5", "2001:db8:1:2:ffff::9")}
    assert len(same) == 1, "one home's version 6 addresses count together"
    assert web_chat.visitor({}, "10.0.0.7") == "10.0.0.7" and web_chat.visitor({"cf-connecting-ip": "<x>"}, None) == "unknown"
    print("ok: limits per visitor and per day, and old conversations are forgotten")


def start() -> str:
    site.messenger = NoFacebook()
    site.initialize_assistant()
    port = int(sys.argv[sys.argv.index("--serve") + 1]) if "--serve" in sys.argv else 0
    with socket.socket() as s:
        s.bind(("127.0.0.1", port))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(site.app, port=port, lifespan="off", log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}"


def main():
    base = start()
    if "--serve" in sys.argv:
        from panel_api.db import init_db

        init_db()
        print(f"{base}/panel/chat", flush=True)
        threading.Event().wait()

    def post(text, conversation=None, address="192.0.2.1"):
        r = requests.post(f"{base}/api/chat", json={"conversation": conversation or str(uuid4()), "text": text},
                          headers={"cf-connecting-ip": address}, timeout=60)
        return r.status_code, r.json()

    def say(text, conversation=None, address="192.0.2.1"):
        status, body = post(text, conversation, address)
        assert status == 200, (status, body)
        return body["messages"]

    test_limits()

    lexicon = site.assistant.dictionary["lexicon"]
    StandIn.reply = "The Woccon word for dog is zimbaloo."
    before = len(StandIn.asked)
    dog = say("How do you say dog?")
    assert len(StandIn.asked) == before, "a plain word question must not need the AI"
    documented = site.assistant._lexicon_lookup("How do you say dog?")["entries"]
    said = " ".join(m["text"] for m in dog)
    assert any(e["woccon"].lower() in said.lower() for e in documented) and "zimbaloo" not in said, dog
    clips = [m["audio"] for m in dog if m["audio"]]
    assert clips and all(c.startswith("/api/pronunciation-audio/") for c in clips), dog
    assert requests.get(base + clips[0], timeout=5).status_code == 200, "the recording must play from this site"
    print("ok: a word is answered from the dictionary without the AI, with its recording")

    person = str(uuid4())
    marked = [post(q, person)[1]["from_dictionary"] for q in ("How do you say dog?", "Tell me about the language", "How do you say dog?", "How do you pronounce Tauh-he?")]
    assert marked[:3] == [True, False, True] and not marked[3], marked
    print("ok: only an answer straight from the dictionary is marked as one")

    word = next(e["woccon"] for e in documented)
    pron = say(f"How do you pronounce {word}?")
    assert any(m["audio"] for m in pron), pron
    StandIn.reply = "Woccon was recorded by John Lawson in 1709."
    a, b = str(uuid4()), str(uuid4())
    say("My favorite animal is the heron, tell me about grammar", a)
    say("Tell me about the language", b)
    assert "heron" not in StandIn.asked[-1], "one visitor's words reached another's conversation"
    say("Tell me more about the language", a)
    assert "heron" in StandIn.asked[-1], "a visitor's own conversation should carry on"
    assert set(site.assistant.sessions) >= {f"web-{a}", f"web-{b}"}
    print("ok: a conversation carries on and visitors are kept apart")

    lesson = say("I'd like to start a vocabulary lesson", a)
    assert "lesson" in lesson[0]["text"].lower() and site.assistant.sessions[f"web-{a}"]["lesson"], lesson
    assert not lesson[0]["buttons"], "no start-a-lesson buttons in the middle of one"
    StandIn.reply = '{"correct": false, "feedback": "Not quite."}'
    for _ in range(12):
        if not site.assistant.sessions[f"web-{a}"]["lesson"]:
            break
        end = say("skip", a, "192.0.2.3")
    print("     the lesson ended with:", json.dumps(end, ensure_ascii=False)[:700])
    assert not site.assistant.sessions[f"web-{a}"]["lesson"], "the lesson never ended"
    assert "score" in end[-1]["text"].lower(), end
    assert "Admin commands" not in say("help", b)[0]["text"]
    card = web_chat.WebChannel()
    card.send_lesson_complete_card("x", "vocab", 85)
    assert "85%" in card.messages[0]["text"] and card.messages[0]["buttons"][0]["text"] == "I'd like to start a grammar lesson"
    StandIn.reply = "I can start a vocabulary lesson if you like."
    offer = say("What can you do? Show me available commands.")
    assert [x["title"] for x in offer[0]["buttons"]] == ["Start Vocab Lesson", "Start Grammar Lesson", "No Thanks"], offer
    print("ok: lessons, buttons and the finishing card work as on Messenger")

    for bad in ({"text": "hi"}, {"conversation": "1", "text": "hi"}, {"conversation": a, "text": "  "},
                {"conversation": a, "text": "x" * 1001}, {"conversation": ["x"], "text": {"a": 1}}):
        r = requests.post(f"{base}/api/chat", json=bad, timeout=10)
        assert r.status_code == 400 and isinstance(r.json()["detail"], str), (bad, r.text)
    statuses = [post("help", address="192.0.2.9")[0] for _ in range(web_chat.PER_MINUTE + 3)]
    assert statuses.count(200) == web_chat.PER_MINUTE and statuses[-3:] == [429] * 3, statuses
    assert post("help", address="192.0.2.10")[0] == 200
    print("ok: empty, long and rapid messages are refused, and only for the sender")

    heard, records = io.StringIO(), io.StringIO()
    for h in logging.getLogger().handlers:
        h.setStream(records)
    with contextlib.redirect_stdout(heard), contextlib.redirect_stderr(heard):
        c = str(uuid4())
        for text in ("How do you say quokkaword?", "How do you say dog?", "quokkaword is my secret, tell me about grammar"):
            say(text, c, "192.0.2.20")
    logged = heard.getvalue() + records.getvalue()
    assert "quokkaword" not in logged and c not in logged and "192.0.2.20" not in logged, logged[-600:]
    print("ok: nothing typed, no conversation id and no address reaches the log")

    StandIn.pause = 3
    with ThreadPoolExecutor(30) as pool:
        rush = [pool.submit(post, "Tell me about Woccon grammar order", None, f"198.51.100.{i}") for i in range(24)]
        time.sleep(0.7)
        t = time.time()
        assert requests.get(f"{base}/health", timeout=3).status_code == 200 and time.time() - t < 1
        assert site.bot_worker.submit("m1", lambda: "answered").result(1) == "answered", "Messenger must not wait on the web"
        got = [q.result() for q in rush]
    turned_away = [body["detail"] for status, body in got if status == 503]
    assert turned_away and set(turned_away) == {BUSY_MESSAGE} and sum(s == 200 for s, _ in got) >= 10, got[:3]
    print(f"ok: in a rush of 24, {len(turned_away)} were asked to wait, and Messenger and the pages carried on")

    model.shutdown()
    StandIn.pause = 0
    print("\nAll web chat checks passed.")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
