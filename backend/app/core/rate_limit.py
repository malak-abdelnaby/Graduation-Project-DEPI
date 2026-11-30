"""A small in-memory rate limiter (sliding window).

Used to slow down password guessing on login and mass account creation.

Limitation, on purpose: the counters live in this process's memory. That's fine for one
backend container (our deployment, see ADR-0001). With several replicas, each would
count separately, and the counters would have to move to the database or Redis.
"""

import threading
import time
from collections import defaultdict, deque

_ALL_LIMITERS: list["SlidingWindowRateLimiter"] = []


def reset_all_limiters() -> None:
    """Clear every limiter's counters (used by tests)."""
    for limiter in _ALL_LIMITERS:
        limiter.reset()


class SlidingWindowRateLimiter:
    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()  # sync endpoints run in a thread pool
        _ALL_LIMITERS.append(self)

    def hit(self, key: str) -> bool:
        """Record an attempt for `key`. Return False if the limit is already reached."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window_seconds:
                hits.popleft()
            if len(hits) >= self.max_attempts:
                return False
            hits.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
