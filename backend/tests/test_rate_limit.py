"""Unit tests for the sliding-window rate limiter (no database or HTTP needed)."""

from unittest.mock import patch

from app.core.rate_limit import SlidingWindowRateLimiter


def test_allows_up_to_the_limit_then_blocks() -> None:
    limiter = SlidingWindowRateLimiter(max_attempts=3, window_seconds=60)
    assert [limiter.hit("k") for _ in range(4)] == [True, True, True, False]


def test_keys_are_independent() -> None:
    limiter = SlidingWindowRateLimiter(max_attempts=1, window_seconds=60)
    assert limiter.hit("a") and limiter.hit("b")


def test_attempts_expire_after_the_window() -> None:
    limiter = SlidingWindowRateLimiter(max_attempts=1, window_seconds=60)
    with patch("app.core.rate_limit.time.monotonic", return_value=1000.0):
        assert limiter.hit("k")
        assert not limiter.hit("k")
    with patch("app.core.rate_limit.time.monotonic", return_value=1061.0):
        assert limiter.hit("k")
