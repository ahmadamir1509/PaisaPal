"""Small in-memory rate limiter for the public (not logged in) endpoints."""

import threading
import time
from collections import deque

from fastapi import HTTPException

_hits: dict[str, deque] = {}
_lock = threading.Lock()


def _queue(key: str, seconds: int) -> deque:
    now = time.monotonic()
    if len(_hits) > 5000:  # do not grow without limit; old keys are useless anyway
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > 900]:
            del _hits[k]
    q = _hits.setdefault(key, deque())
    while q and now - q[0] > seconds:
        q.popleft()
    return q


def check(key: str, limit: int, seconds: int) -> None:
    """Raise 429 if the key already used up its limit (does not count this call)."""
    with _lock:
        if len(_queue(key, seconds)) >= limit:
            raise HTTPException(429, "Too many attempts. Please wait a few minutes and try again.")


def record(key: str, seconds: int) -> None:
    with _lock:
        _queue(key, seconds).append(time.monotonic())


def hit(key: str, limit: int, seconds: int) -> None:
    check(key, limit, seconds)
    record(key, seconds)


def clear(key: str) -> None:
    with _lock:
        _hits.pop(key, None)


def reset() -> None:
    with _lock:
        _hits.clear()
