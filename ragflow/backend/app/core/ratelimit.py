"""A small sliding-window rate limiter. One backend process, so memory is enough."""

import threading
import time
from collections import deque
from collections.abc import Callable

from app.core.errors import AppError


class RateLimiter:
    def __init__(
        self, limit: int, window: float = 60.0, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit, self.window, self._clock = limit, window, clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                wait = int(hits[0] + self.window - now) + 1
                raise AppError(429, "rate_limited", f"Too many requests. Try again in {wait} s.")
            hits.append(now)
            if len(self._hits) > 10_000:  # forget users who went quiet
                self._hits = {k: v for k, v in self._hits.items() if v and v[-1] > now - self.window}
