#!/usr/bin/env python3
"""When an AI doesn't start to answer, the bot soon asks again, in turn with the backup, and says so only in the log."""
import json
import os
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
asked = []


class Azure(BaseHTTPRequestHandler):
    status = 200
    stuck = 0          # how many of the next questions it takes and never answers
    halfway = False    # stop in the middle of the next answer

    def do_POST(self):
        question = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        name = self.path.split("/")[1]
        asked.append((name, self.headers["api-key"]))
        if Azure.stuck:
            Azure.stuck -= 1
            time.sleep(8)
            return
        if question.get("stream") and (name == "backup" or Azure.status == 200):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.end_headers()
            pieces = [{"choices": [{"delta": {"content": x}, "finish_reason": None}]} for x in ("from ", name, " ʔą")] + [{"choices": []}]
            if Azure.halfway:
                Azure.halfway, pieces = False, pieces[:1]
            else:
                pieces.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
            for p in pieces:
                self.wfile.write(b"data: " + json.dumps(p, ensure_ascii=False).encode() + b"\n\n")
                self.wfile.flush()
                time.sleep(0.02)
            self.wfile.write(b"data: [DONE]\n\n")
            return
        body = json.dumps({"choices": [{"message": {"content": f"from {name}"}}]}).encode()
        self.send_response(Azure.status if name == "main" else 200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Azure)
threading.Thread(target=server.serve_forever, daemon=True).start()
silent = socket.create_server(("127.0.0.1", 0), backlog=10)
address = "http://127.0.0.1:{}/{}/services.ai.azure.com".format
MAIN, BACKUP = address(server.server_port, "main"), address(server.server_port, "backup")
STUCK = address(silent.getsockname()[1], "main")
key_file = Path(tempfile.mkdtemp()) / "bot-backup-ai.env"
os.environ.update(
    LOCAL_LLM="false", ALLOW_ANTHROPIC_FALLBACK="false", CHAT_TIMEOUT_SECONDS="7",
    FOUNDRY_ENDPOINT=STUCK, FOUNDRY_API_KEY="main-key", FOUNDRY_DEPLOYMENT="scout",
    FOUNDRY_BACKUP_ENDPOINT=BACKUP, FOUNDRY_BACKUP_KEY_FILE=str(key_file),
)
import llm_client as llm  # noqa: E402

ASK = [{"role": "user", "content": "hello"}]


def chat():
    started = time.time()
    try:
        text = llm.bot_chat("m", ASK)["message"]["content"]
    except llm.ModelUnavailable:
        text = None
    return text, time.time() - started


def main():
    text, took = chat()
    assert text is None and 6 < took < 8, (text, took)
    print("ok: with no backup key stored, it gives up in time")

    key_file.write_text("FOUNDRY_BACKUP_API_KEY=backup-key\n")
    llm._main_resting_until = 0
    text, took = chat()
    assert text == "from backup ʔą" and took < 4, (text, took)
    assert asked == [("backup", "backup-key")], "each AI must get its own key"
    text, took = chat()
    assert text == "from backup ʔą" and took < 0.6, "a stuck main AI should be skipped for a minute"
    print("ok: a key stored later works at once, and the backup answers when the main AI is stuck")

    llm._main_resting_until = 0
    os.environ["FOUNDRY_ENDPOINT"] = MAIN
    asked.clear()
    assert chat()[0] == "from main ʔą" and asked == [("main", "main-key")], asked
    Azure.status = 500
    assert chat()[0] == "from backup ʔą"
    Azure.status = 200
    print("ok: the main AI is used when it answers, and the backup when it fails")

    llm._main_resting_until = 0
    os.environ["FOUNDRY_ENDPOINT"], os.environ["FOUNDRY_BACKUP_ENDPOINT"] = MAIN, STUCK
    llm._main_resting_until = time.monotonic() + 60
    assert chat()[0] == "from main ʔą", "if the backup is stuck too, the main AI gets another try"
    asked.clear()
    os.environ["FOUNDRY_BACKUP_ENDPOINT"] = BACKUP
    llm.llm_chat("m", ASK, {})
    assert asked == [("main", "main-key")], "long jobs such as extraction stay on the main AI"
    print("ok: each covers for the other, and extraction never uses the backup")

    llm._main_resting_until, Azure.stuck = 0, 2
    text, took = chat()
    assert text == "from main ʔą" and 6 <= took < 7, (text, took)
    llm._main_resting_until, Azure.halfway = 0, True
    text, took = chat()
    assert text == "from backup ʔą" and took < 1, (text, took)
    print("ok: when both get stuck once, a third try answers, and an answer cut off halfway is asked for again")


if __name__ == "__main__":
    main()
