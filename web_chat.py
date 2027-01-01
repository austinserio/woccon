"""The bot on the web page (/panel/chat): the same answers as on Messenger, collected instead of sent to Facebook.

Anyone can use it without signing in, and every answer costs money, so there are limits: per visitor, for the whole
site per day, and on how many can wait at once. It has its own queue, so a rush on the web can't hold up Messenger.
What people type is not logged or saved. A conversation is forgotten after an hour without a message.
"""
import ipaddress
import logging
import os
import re
import threading
import time
from collections import OrderedDict, deque
from typing import Any, Callable, Deque, Dict, List
from urllib.parse import urlsplit

from bot_worker import BotWorker
from messenger_integration import MENU_TEXT, QUICK_REPLY_TEXT, MessengerIntegration

MAX_LETTERS = 1000
PER_MINUTE = 20  # one address, which can be a whole classroom
PER_HOUR = 200
FORGET_AFTER = 3600
KEEP_AT_MOST = 500
CONVERSATION = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")

TOO_FAST = "You're sending messages quickly. Please wait a minute and try again."
DAY_FULL = "The chat has reached its limit for today. Please try again tomorrow, or look words up in the Dictionary."

worker = BotWorker(workers=int(os.environ.get("WEB_CHAT_WORKERS", "3")), max_waiting=12, max_per_person=2, name="webchat")


def keep_quiet(*args) -> None:
    """Used in place of print, so a public visitor's words and conversation id stay out of the server's log."""


def _not_web_chat(record: logging.LogRecord) -> bool:
    """The bot logs each question for Messenger. For the web chat only errors are logged."""
    return record.levelno >= logging.ERROR or not (record.threadName or "").startswith("webchat")


for _handler in logging.getLogger().handlers:  # set up when messenger_integration is imported
    _handler.addFilter(_not_web_chat)


class TooMany(Exception):
    """This visitor, or the site, has used up its questions for now."""


class WebChannel(MessengerIntegration):
    """Stands in for Facebook while one message is answered, and keeps what would have been sent."""

    def __init__(self):
        super().__init__("", "")
        self.messages: List[Dict[str, Any]] = []

    def _say(self, text: str, buttons: List[Dict[str, str]] = (), audio: str | None = None) -> Dict[str, Any]:
        self.messages.append({"text": text, "buttons": list(buttons), "audio": audio})
        return {}

    def send_message(self, recipient_id, message_text):
        return self._say(message_text)

    def send_quick_replies(self, recipient_id, message_text, quick_replies):
        return self._say(message_text, [{"title": q["title"], "text": QUICK_REPLY_TEXT.get(q["payload"], q["payload"])} for q in quick_replies])

    def send_generic_template(self, recipient_id, elements):
        for e in elements:
            self._say(f"**{e['title']}**\n{e['subtitle']}", [{"title": b["title"], "text": MENU_TEXT[b["payload"]]} for b in e["buttons"]])
        return {}

    def send_audio_attachment(self, recipient_id, audio_url, *args, **kwargs):
        clip = urlsplit(audio_url).path  # the page is on the same site
        if self.messages and not self.messages[-1]["audio"]:
            self.messages[-1]["audio"] = clip
        else:
            self._say("", audio=clip)
        return {}

    def send_typing_indicator(self, recipient_id, typing_on=True):
        return {}


class Limits:
    def __init__(self, now: Callable[[], float] = time.time):
        self.now = now
        self._lock = threading.Lock()
        self._by_address: Dict[str, Deque[float]] = {}
        self._all: Deque[float] = deque()
        self._seen: "OrderedDict[str, float]" = OrderedDict()

    def spend(self, address: str) -> None:
        """Count one question, or raise TooMany. A refused one isn't counted."""
        now, a_day = self.now(), int(os.environ.get("WEB_CHAT_DAILY_LIMIT", "1500"))
        with self._lock:
            while self._all and self._all[0] <= now - 86400:
                self._all.popleft()
            for who in [w for w, times in self._by_address.items() if times[-1] <= now - 3600]:
                del self._by_address[who]
            mine = self._by_address.get(address, deque())
            while mine and mine[0] <= now - 3600:
                mine.popleft()
            if len(mine) >= PER_HOUR or sum(t > now - 60 for t in mine) >= PER_MINUTE:
                raise TooMany(TOO_FAST)
            if len(self._all) >= a_day:
                raise TooMany(DAY_FULL)
            mine.append(now)
            self._by_address[address] = mine
            self._all.append(now)

    def touch(self, conversation: str) -> List[str]:
        """Note that a conversation is in use, and return the ones to forget."""
        now, old = self.now(), []
        with self._lock:
            self._seen[conversation] = now
            self._seen.move_to_end(conversation)
            while self._seen and (len(self._seen) > KEEP_AT_MOST or next(iter(self._seen.values())) <= now - FORGET_AFTER):
                old.append(self._seen.popitem(last=False)[0])
        return old


limits = Limits()


def visitor(headers, client_host: str | None) -> str:
    """Who is asking, for the limits only. Cloudflare sets this header itself, whatever the visitor sends."""
    given = headers.get("cf-connecting-ip") or client_host or ""
    try:
        address = ipaddress.ip_address(given)
    except ValueError:
        return "unknown"
    # One home has a whole /64 of version 6 addresses.
    return str(ipaddress.ip_network((address, 64), strict=False)) if address.version == 6 else str(address)
