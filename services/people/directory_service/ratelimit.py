"""Sliding-window attempt limiter for the code-entry forms (activation, briefings)."""
from __future__ import annotations

import threading
import time
from collections import deque

ATTEMPTS = 10
WINDOW_SECONDS = 300


class RateLimiter:
    def __init__(self, attempts: int = ATTEMPTS, window: float = WINDOW_SECONDS, clock=time.monotonic):
        self.attempts = attempts
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """Record one attempt for ``key``; False when the window already holds the maximum."""
        now = self.clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.attempts:
                return False
            hits.append(now)
            return True

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)
