from contextlib import contextmanager
from contextvars import ContextVar

from .usage import UsageTracker

active_usage: ContextVar[UsageTracker | None] = ContextVar(
    "active_usage",
    default=None,
)


@contextmanager
def track_usage():
    tracker = UsageTracker()
    token = active_usage.set(tracker)

    try:
        yield tracker
    finally:
        active_usage.reset(token)


def record_usage(tracker, *, success, metadata=None):
    tracker.record(
        success=success,
        metadata=metadata,
    )

    current = active_usage.get()

    if current is not None and current is not tracker:
        current.record(
            success=success,
            metadata=metadata,
        )
