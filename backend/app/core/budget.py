"""A time budget for long jobs.

On serverless hosting a function is stopped after a fixed time (300 seconds on Vercel Hobby). Long loops (discovery,
verification, company research, scheduled runs) check `expired()` and stop cleanly, keeping what they finished.
Every one of those loops works oldest-first, so the next run picks up where this one stopped.

Without a budget (Docker, Render) `expired()` is always False and nothing changes.
"""
import time
from contextlib import contextmanager
from contextvars import ContextVar

_deadline: ContextVar[float | None] = ContextVar("greenhire_deadline", default=None)


@contextmanager
def limit(seconds: float | None):
    """Run the block with a deadline `seconds` from now. A tighter deadline already in force is kept."""
    if not seconds:
        yield
        return
    new = time.monotonic() + seconds
    current = _deadline.get()
    token = _deadline.set(new if current is None else min(current, new))
    try:
        yield
    finally:
        _deadline.reset(token)


def remaining() -> float | None:
    d = _deadline.get()
    return None if d is None else d - time.monotonic()


def expired(reserve: float = 0) -> bool:
    """True when fewer than `reserve` seconds are left. Pass a reserve before starting a step that takes a while."""
    left = remaining()
    return left is not None and left <= reserve
