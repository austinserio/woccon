"""Runs the bot's answers away from the web server's event loop.

The web server handles every page on one event loop. An answer can wait many seconds on the
language model, so running one there froze the whole site (Dec 31, 2026). Answers run here
instead: a few at a time, in order for each person, with a limit on how many can wait.
"""
import logging
import os
import threading
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Deque, Dict, Tuple

log = logging.getLogger("bot_worker")

BUSY_MESSAGE = "I'm getting a lot of questions right now. Please try again in a minute."


class BotBusy(Exception):
    """Too many questions are already waiting."""


class BotWorker:
    def __init__(self, workers: int = 4, max_waiting: int = 20, max_per_person: int = 3, name: str = "bot"):
        self.max_waiting = max_waiting
        self.max_per_person = max_per_person
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=name)
        self._lock = threading.Lock()
        self._jobs: Dict[str, Deque[Tuple[Future, Callable, tuple]]] = {}
        self._total = 0

    def submit(self, person: str, fn: Callable, *args: Any) -> Future:
        """Queue fn(*args). One person's jobs run one after another; raises BotBusy when full."""
        future: Future = Future()
        with self._lock:
            jobs = self._jobs.get(person)
            if self._total >= self.max_waiting or (jobs and len(jobs) >= self.max_per_person):
                raise BotBusy()
            self._total += 1
            if jobs is not None:
                jobs.append((future, fn, args))
                return future
            self._jobs[person] = deque([(future, fn, args)])
        self._pool.submit(self._run_next, person)
        return future

    def _run_next(self, person: str) -> None:
        with self._lock:
            future, fn, args = self._jobs[person][0]
        try:
            if future.set_running_or_notify_cancel():
                try:
                    future.set_result(fn(*args))
                except Exception as e:
                    log.exception("Bot job failed")
                    future.set_exception(e)
        finally:
            with self._lock:
                jobs = self._jobs[person]
                jobs.popleft()
                self._total -= 1
                more = bool(jobs)
                if not more:
                    del self._jobs[person]
            if more:
                # Back of the line, so one person can't hold a worker.
                self._pool.submit(self._run_next, person)


bot_worker = BotWorker(
    workers=int(os.environ.get("BOT_WORKERS", "4")),
    max_waiting=int(os.environ.get("BOT_MAX_WAITING", "20")),
)
