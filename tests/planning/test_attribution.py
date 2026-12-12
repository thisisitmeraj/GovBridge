from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from govbridge.planning.attribution import (
    active_usage,
    record_usage,
    track_usage,
)
from govbridge.planning.usage import UsageTracker


def test_isolated_worker_usage():
    shared = UsageTracker()
    barrier = Barrier(3, timeout=5)

    def worker(tokens):
        with track_usage() as tracker:
            barrier.wait()

            record_usage(
                shared,
                success=True,
                metadata={
                    "promptTokenCount": tokens,
                    "candidatesTokenCount": 10,
                    "totalTokenCount": tokens + 10,
                },
            )

            return tracker.snapshot()

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(worker, [100, 200, 300]))

    assert [r.total_tokens for r in results] == [110, 210, 310]

    assert shared.snapshot().total_tokens == 630
    assert shared.snapshot().attempts == 3


def test_context_reset():
    with track_usage() as tracker:
        assert active_usage.get() is tracker

    assert active_usage.get() is None


def test_unknown_usage_attribution():
    shared = UsageTracker()

    with track_usage() as tracker:
        record_usage(shared, success=False)

    assert tracker.snapshot().unknown_usage_attempts == 1
    assert shared.snapshot().unknown_usage_attempts == 1


def test_no_double_counting():
    with track_usage() as tracker:
        record_usage(tracker, success=True)

    assert tracker.snapshot().attempts == 1
