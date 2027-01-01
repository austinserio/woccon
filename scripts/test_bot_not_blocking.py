#!/usr/bin/env python3
"""A bot answer that hangs must not hold up the site.

Runs the real app on this machine with a language model service that never answers, asks it
several questions at once through /message and the Messenger webhook, and times other pages.
"""
import os
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

# A service that accepts the connection and then says nothing, as Azure did.
silent = socket.create_server(("127.0.0.1", 0), backlog=50)
os.environ.update(
    LOCAL_LLM="false",
    FOUNDRY_ENDPOINT=f"http://127.0.0.1:{silent.getsockname()[1]}/services.ai.azure.com",
    FOUNDRY_API_KEY="test",
    CHAT_TIMEOUT_SECONDS="4",
    ALLOW_ANTHROPIC_FALLBACK="false",
    WOCCON_LANGUAGE_SOURCE="json",
    ENABLE_TYPING_INDICATORS="false",
    DATABASE_URL="sqlite://",
)

import requests  # noqa: E402
import uvicorn  # noqa: E402

import app as site  # noqa: E402
from bot_worker import BUSY_MESSAGE, BotBusy, BotWorker  # noqa: E402
from woccon_llama_integration import UNREACHABLE_MESSAGE, WocconAssistant  # noqa: E402


class FakeMessenger:
    def __init__(self):
        self.sent = []

    def process_webhook(self, data):
        return data["test_messages"]

    def send_typing_indicator(self, *a):
        time.sleep(0.5)
        return {}

    def send_message(self, user_id, text):
        self.sent.append((user_id, text))
        return {}

    send_quick_replies = send_message

    def send_audio_attachment(self, *a):
        return {}


def test_worker():
    w = BotWorker(workers=2, max_waiting=4, max_per_person=3)
    order, gate = [], threading.Event()
    jobs = [w.submit("ann", lambda i=i: (gate.wait(5), order.append(i))) for i in range(3)]
    try:
        w.submit("ann", print)
        raise AssertionError("a fourth question from one person should be refused")
    except BotBusy:
        pass
    other = w.submit("bo", lambda: "bo answered")
    assert other.result(2) == "bo answered", "one person's queue must not hold up another"
    gate.set()
    [j.result(5) for j in jobs]
    assert order == [0, 1, 2], order
    bad = w.submit("cy", lambda: 1 / 0)
    assert isinstance(bad.exception(2), ZeroDivisionError)
    assert w.submit("cy", lambda: 7).result(2) == 7
    time.sleep(0.1)
    assert not w._jobs and w._total == 0
    print("ok: queue keeps order, refuses floods and recovers from errors")


def main():
    test_worker()
    site.assistant = WocconAssistant()
    site.assistant_ready.set()
    site.messenger = FakeMessenger()
    site.get_messenger = lambda: site.messenger
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(site.app, port=port, lifespan="off", log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    while not server.started:
        time.sleep(0.05)

    def ask(text, **extra):
        t = time.time()
        r = requests.post(f"{base}/message", json={"text": text, **extra}, timeout=60)
        return r.status_code, r.json(), time.time() - t

    with ThreadPoolExecutor(30) as pool:
        started = time.time()
        questions = [pool.submit(ask, "Tell me about Woccon grammar order") for _ in range(7)]
        word = pool.submit(ask, "What is the word for dog?")
        hook = requests.post(
            f"{base}/webhook",
            json={"object": "page", "entry": [], "test_messages": [{"user_id": "m1", "text": "Tell me about grammar"}]},
            timeout=10,
        )
        assert hook.status_code == 200
        slowest = 0.0
        while time.time() - started < 5:
            t = time.time()
            assert requests.get(f"{base}/health", timeout=3).status_code == 200
            slowest = max(slowest, time.time() - t)
            time.sleep(0.05)
        assert not all(q.done() for q in questions), "the questions should still be waiting"
        assert slowest < 1, f"another page waited {slowest:.1f}s on the bot"
        print(f"ok: with 9 stuck questions the slowest other page took {slowest:.2f}s")

        for q in questions:
            status, body, took = q.result()
            assert status == 200 and body["response"] == UNREACHABLE_MESSAGE, body
            assert took < 20, took
        status, body, _ = word.result()
        assert status == 200 and "Error" not in body["response"], body
        documented = site.assistant._lexicon_lookup("What is the word for dog?")["entries"]
        assert documented and any(e["woccon"].lower() in body["response"].lower() for e in documented), body
        print("ok: people get a plain message, and a documented word is still answered")

        flood = list(pool.map(lambda _: ask("Tell me about Woccon grammar order"), range(28)))
        refused = [b for s, b, _ in flood if s == 503]
        assert refused and all(b["detail"] == BUSY_MESSAGE for b in refused), flood[:2]
        print(f"ok: in a flood of 28, {len(refused)} were turned away at once")
    assert ("m1", UNREACHABLE_MESSAGE) in site.messenger.sent, site.messenger.sent
    assert not [u for u in site.assistant.sessions if u.startswith("api-")], "one-off sessions must not pile up"
    print("ok: Messenger got its reply too")
    print("\nAll bot blocking checks passed.")
    sys.stdout.flush()
    os._exit(0)  # workers may still be waiting on the silent service


if __name__ == "__main__":
    main()
