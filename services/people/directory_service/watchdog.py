"""Restart the worker when an operation runs past its deadline.

libxml2 evaluates XPath without holding Python's GIL, so gunicorn's gthread heartbeat keeps beating while a
request thread is stuck in an expensive expression (``//*[count(//*[count(//*)>0])>0]`` runs for many
minutes on the directory). The thread cannot be interrupted, so the worker process exits instead and the
gunicorn arbiter starts a fresh one. Labs then come back unseeded, and the validator re-seeds them.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import contextmanager

log = logging.getLogger("people.watchdog")

OP_DEADLINE_SECONDS = 10.0


def restart_worker(late: list[str]) -> None:
    log.error("operation(s) %s ran past %.0f s; restarting the worker", ", ".join(late), OP_DEADLINE_SECONDS)
    logging.shutdown()
    os._exit(1)            # gunicorn's arbiter replaces a worker that exits (codes 3 and 4 would stop it)


class Watchdog:
    def __init__(self, deadline: float = OP_DEADLINE_SECONDS, on_expire=restart_worker, interval: float = 0.5):
        self.deadline, self.on_expire, self.interval = deadline, on_expire, interval
        self._running: dict[int, tuple[float, str]] = {}
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._counter = 0

    @contextmanager
    def track(self, label: str):
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._watch, name="op-watchdog", daemon=True)
                self._thread.start()
            self._counter += 1
            token = self._counter
            self._running[token] = (time.monotonic(), label)
        try:
            yield
        finally:
            with self._lock:
                self._running.pop(token, None)

    def _watch(self) -> None:
        while True:
            time.sleep(self.interval)
            now = time.monotonic()
            with self._lock:
                late = [label for started, label in self._running.values() if now - started > self.deadline]
            if late:
                self.on_expire(late)
                return


# One per process: the process is what gets replaced.
WATCHDOG = Watchdog()
