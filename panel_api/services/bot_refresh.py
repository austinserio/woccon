"""Keeps the bot's words and rules the same as the database's.

Any saved change to the dictionary or the rules made in this app has the bot read them again a
moment later, on its own thread, so nobody waits for it and a run of approvals is one read.
Scripts that change the database from outside still need POST /admin/reload-language.
"""
import logging
import threading
import time
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from panel_api.db import CanonicalLexicon, CanonicalRule
from panel_api.services.language_snapshot import sync_assistant_from_panel_db

log = logging.getLogger("bot_refresh")

SETTLE_SECONDS = 1.0
RETRY_SECONDS = 30.0

_changed = threading.Event()
_bot: Any = None


def keep_fresh(assistant: Any) -> None:
    """Refresh this assistant from now on."""
    global _bot
    first, _bot = _bot is None, assistant
    if first:
        event.listen(Session, "after_flush", _note_change)
        event.listen(Session, "after_commit", _after_commit)
        event.listen(Session, "after_rollback", _forget)
        threading.Thread(target=_run, name="bot-refresh", daemon=True).start()


def _note_change(db: Session, _flush) -> None:
    if any(isinstance(row, (CanonicalLexicon, CanonicalRule)) for rows in (db.new, db.dirty, db.deleted) for row in rows):
        db.info["language_changed"] = True


def _after_commit(db: Session) -> None:
    if db.info.pop("language_changed", False):
        _changed.set()


def _forget(db: Session) -> None:
    db.info.pop("language_changed", None)


def _run() -> None:
    while True:
        _changed.wait()
        time.sleep(SETTLE_SECONDS)
        _changed.clear()  # before reading, so a change made during the read has it read again
        try:
            sync_assistant_from_panel_db(_bot)
        except Exception:
            log.exception("The bot could not be refreshed; trying again in %s s", RETRY_SECONDS)
            _changed.set()
            time.sleep(RETRY_SECONDS)
