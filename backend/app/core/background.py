"""A small in-process background job runner.

Expensive work (AI evaluation, report building, CV enrichment, job fetching) runs here
instead of inside the HTTP request, so the user never waits on a model.

- Jobs are keyed: submitting a key that is already queued or running is a no-op, so
  endpoints can safely "ensure" a job on every poll.
- Every job opens its own database session and must be idempotent: the process can
  restart at any time, and the next request simply triggers the job again.
- BACKGROUND_INLINE=true runs jobs synchronously (used by tests).

Limitation (ADR-0001): one backend process. With several replicas this would move to a
queue (e.g. a `jobs` table polled with SELECT ... FOR UPDATE SKIP LOCKED).
"""

import logging
import os
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="bg")
_running: set[str] = set()
_lock = threading.Lock()


def _inline() -> bool:
    return os.environ.get("BACKGROUND_INLINE", "").lower() in {"1", "true", "yes"}


def is_running(key: str) -> bool:
    with _lock:
        return key in _running


def submit(key: str, fn: Callable[..., Any], *args: Any) -> bool:
    """Queue `fn(*args)` under `key`. Returns False if that key is already queued/running."""
    with _lock:
        if key in _running:
            return False
        _running.add(key)

    def run() -> None:
        try:
            fn(*args)
        except Exception:
            logger.exception("background job failed", extra={"fields": {"job": key.split(":")[0]}})
        finally:
            with _lock:
                _running.discard(key)

    if _inline():
        run()
    else:
        _executor.submit(run)
    return True
