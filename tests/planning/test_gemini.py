import httpx
import pytest
from pydantic import BaseModel, ConfigDict

from govbridge.planning import gemini
from govbridge.planning.gemini import GeminiClient
from govbridge.planning.llm import LLMError


class Output(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: str


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setattr(gemini.time, "sleep", lambda _: None)
    return GeminiClient()


def success_response(url, text='{"origin":"Bengaluru"}'):
    return httpx.Response(
        200,
        request=httpx.Request("POST", url),
        json={
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": text}]},
                }
            ]
        },
    )


def test_valid_response(client, monkeypatch):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kwargs: success_response(url),
    )

    result = client.generate("Test", Output)
    assert result.origin == "Bengaluru"


@pytest.mark.parametrize(
    "text",
    [
        "Invalid JSON",
        "{}",
        '{"origin":"Bengaluru","approved":true}',
    ],
)
def test_invalid_response(client, monkeypatch, text):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kwargs: success_response(url, text),
    )

    with pytest.raises(LLMError):
        client.generate("Test", Output)


def test_missing_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(LLMError):
        GeminiClient()


def test_invalid_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "../invalid")

    with pytest.raises(LLMError):
        GeminiClient()


@pytest.mark.parametrize(
    ("status", "expected_attempts"),
    [
        (400, 1),
        (401, 1),
        (403, 1),
        (404, 1),
        (429, 3),
        (500, 3),
        (502, 3),
        (503, 3),
        (504, 3),
    ],
)
def test_http_failure(client, monkeypatch, status, expected_attempts):
    calls = []

    def post(url, **kwargs):
        calls.append(url)

        return httpx.Response(
            status,
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", post)

    with pytest.raises(LLMError, match=str(status)):
        client.generate("Test", Output)

    assert len(calls) == expected_attempts


def test_retry_success(client, monkeypatch):
    calls = []
    delays = []

    def post(url, **kwargs):
        calls.append(url)

        if len(calls) < 3:
            return httpx.Response(
                503,
                request=httpx.Request("POST", url),
            )

        return success_response(url)

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(gemini.time, "sleep", delays.append)

    result = client.generate("Test", Output)

    assert result.origin == "Bengaluru"
    assert len(calls) == 3
    assert delays == [1, 2]


@pytest.mark.parametrize("retry_after", ["60", "invalid"])
def test_retry_deferred(client, monkeypatch, retry_after):
    calls = []

    def post(url, **kwargs):
        calls.append(url)

        return httpx.Response(
            429,
            headers={"Retry-After": retry_after},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", post)

    with pytest.raises(LLMError, match="retry deferred"):
        client.generate("Test", Output)

    assert len(calls) == 1


def test_connection_failure(client, monkeypatch):
    def post(url, **kwargs):
        raise httpx.ConnectError("Connection failed")

    monkeypatch.setattr(httpx, "post", post)

    with pytest.raises(LLMError, match="connection failed"):
        client.generate("Test", Output)
