from threading import BoundedSemaphore, Lock

from .llm import LLMError

MAX_CONCURRENT_INFERENCE = 3

INFERENCE_SLOTS = BoundedSemaphore(MAX_CONCURRENT_INFERENCE)


class InferenceBudget:
    def __init__(self, max_calls=3):
        if type(max_calls) is not int or max_calls < 1:
            raise ValueError("Invalid inference budget")

        self.max_calls = max_calls
        self._used = 0
        self._lock = Lock()

    def reserve(self):
        with self._lock:
            if self._used >= self.max_calls:
                raise LLMError("Inference budget exhausted")

            self._used += 1

    @property
    def used(self):
        with self._lock:
            return self._used


class LimitedClient:
    def __init__(self, client, budget):
        self.client = client
        self.budget = budget

    def generate(self, prompt, schema):
        self.budget.reserve()

        with INFERENCE_SLOTS:
            return self.client.generate(prompt, schema)
