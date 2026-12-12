from threading import Lock

from pydantic import BaseModel, ConfigDict


class UsageSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    attempts: int
    successful_responses: int
    failed_attempts: int
    prompt_tokens: int
    output_tokens: int
    total_tokens: int
    unknown_usage_attempts: int


class UsageTracker:
    def __init__(self):
        self._lock = Lock()
        self._attempts = 0
        self._successful = 0
        self._failed = 0
        self._prompt = 0
        self._output = 0
        self._total = 0
        self._unknown = 0

    def record(self, *, success: bool, metadata=None):
        with self._lock:
            self._attempts += 1

            if success:
                self._successful += 1
            else:
                self._failed += 1

            keys = (
                "promptTokenCount",
                "candidatesTokenCount",
                "totalTokenCount",
            )

            if not isinstance(metadata, dict):
                self._unknown += 1
                return

            values = [metadata.get(key) for key in keys]

            if not all(type(value) is int and value >= 0 for value in values):
                self._unknown += 1
                return

            self._prompt += values[0]
            self._output += values[1]
            self._total += values[2]

    def snapshot(self) -> UsageSnapshot:
        with self._lock:
            return UsageSnapshot(
                attempts=self._attempts,
                successful_responses=self._successful,
                failed_attempts=self._failed,
                prompt_tokens=self._prompt,
                output_tokens=self._output,
                total_tokens=self._total,
                unknown_usage_attempts=self._unknown,
            )
