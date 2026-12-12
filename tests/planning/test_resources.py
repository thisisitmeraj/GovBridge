from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import sleep

import pytest

from govbridge.planning.llm import LLMError
from govbridge.planning.resources import (
    InferenceBudget,
    LimitedClient,
)


class FakeClient:
    def generate(self, prompt, schema):
        return "response"


def test_budget_exhaustion():
    budget = InferenceBudget(max_calls=1)

    client = LimitedClient(FakeClient(), budget)

    assert client.generate("test", None) == "response"

    with pytest.raises(LLMError, match="budget exhausted"):
        client.generate("test", None)

    assert budget.used == 1


def test_shared_budget():
    budget = InferenceBudget(max_calls=3)

    clients = [LimitedClient(FakeClient(), budget) for _ in range(3)]

    for client in clients:
        client.generate("test", None)

    assert budget.used == 3

    with pytest.raises(LLMError):
        clients[0].generate("test", None)


def test_concurrent_budget():
    budget = InferenceBudget(max_calls=3)

    def attempt(_):
        try:
            budget.reserve()
            return True
        except LLMError:
            return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt, range(20)))

    assert sum(results) == 3
    assert budget.used == 3


def test_process_concurrency_limit():
    lock = Lock()
    active = 0
    peak = 0

    class SlowClient:
        def generate(self, prompt, schema):
            nonlocal active, peak

            with lock:
                active += 1
                peak = max(peak, active)

            try:
                sleep(0.05)
                return "response"
            finally:
                with lock:
                    active -= 1

    def run(_):
        client = LimitedClient(
            SlowClient(),
            InferenceBudget(max_calls=1),
        )

        return client.generate("test", None)

    with ThreadPoolExecutor(max_workers=9) as pool:
        results = list(pool.map(run, range(9)))

    assert len(results) == 9
    assert 1 <= peak <= 3


def test_failed_call_consumes_budget():
    class FailingClient:
        def generate(self, prompt, schema):
            raise LLMError("Inference failed")

    budget = InferenceBudget(max_calls=1)
    client = LimitedClient(FailingClient(), budget)

    with pytest.raises(LLMError, match="Inference failed"):
        client.generate("test", None)

    assert budget.used == 1


def test_slot_released_after_failure():
    class FailingClient:
        def generate(self, prompt, schema):
            raise LLMError("Inference failed")

    for _ in range(3):
        client = LimitedClient(
            FailingClient(),
            InferenceBudget(max_calls=1),
        )

        with pytest.raises(LLMError):
            client.generate("test", None)

    client = LimitedClient(
        FakeClient(),
        InferenceBudget(max_calls=1),
    )

    assert client.generate("test", None) == "response"
