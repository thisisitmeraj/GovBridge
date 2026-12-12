from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from pydantic import BaseModel

from govbridge.planning.gemini import GeminiClient
from govbridge.planning.llm import LLMError
from govbridge.planning.usage import UsageTracker

METADATA = {
    "promptTokenCount": 22,
    "candidatesTokenCount": 31,
    "totalTokenCount": 53,
}


class Output(BaseModel):
    origin: str


def test_known_usage():
    tracker = UsageTracker()
    tracker.record(success=True, metadata=METADATA)

    result = tracker.snapshot()

    assert result.attempts == 1
    assert result.total_tokens == 53
    assert result.unknown_usage_attempts == 0


def test_unknown_usage():
    tracker = UsageTracker()
    tracker.record(success=False)

    result = tracker.snapshot()

    assert result.failed_attempts == 1
    assert result.unknown_usage_attempts == 1


def test_invalid_metadata():
    tracker = UsageTracker()

    tracker.record(
        success=True,
        metadata={"totalTokenCount": -1},
    )

    assert tracker.snapshot().unknown_usage_attempts == 1


def test_concurrent_accounting():
    tracker = UsageTracker()

    def record(_):
        tracker.record(
            success=True,
            metadata=METADATA,
        )

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(record, range(100)))

    result = tracker.snapshot()

    assert result.attempts == 100
    assert result.total_tokens == 5300
    assert result.prompt_tokens == 2200
    assert result.output_tokens == 3100


@pytest.mark.parametrize("valid", [True, False])
def test_client_usage(monkeypatch, valid):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    text = '{"origin":"Bengaluru"}' if valid else "{}"

    def post(url, **kwargs):
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "usageMetadata": METADATA,
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": text}]},
                    }
                ],
            },
        )

    monkeypatch.setattr(httpx, "post", post)

    client = GeminiClient()

    if valid:
        client.generate("Test", Output)
    else:
        with pytest.raises(LLMError):
            client.generate("Test", Output)

    usage = client.usage.snapshot()

    assert usage.attempts == 1
    assert usage.total_tokens == 53
    assert usage.successful_responses == int(valid)
    assert usage.failed_attempts == int(not valid)
