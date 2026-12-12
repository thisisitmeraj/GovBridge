import os
import re
import time

import httpx
from pydantic import BaseModel, ValidationError

from .attribution import record_usage
from .llm import LLMError
from .usage import UsageTracker

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3


class GeminiClient:
    def __init__(self):
        self.key = os.environ.get("GEMINI_API_KEY")
        self.model = os.environ.get(
            "GEMINI_MODEL",
            "gemini-3.5-flash-lite",
        )
        self.usage = UsageTracker()

        if not self.key:
            raise LLMError("Gemini API key missing")

        if not re.fullmatch(r"[a-zA-Z0-9._-]+", self.model):
            raise LLMError("Invalid model name")

    def generate(
        self,
        prompt: str,
        schema: type[BaseModel],
    ) -> BaseModel:
        if not prompt.strip() or len(prompt) > 8000:
            raise LLMError("Invalid prompt")

        url = (
            "https://generativelanguage.googleapis.com/"
            f"v1beta/models/{self.model}:generateContent"
        )

        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": 1024,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema.model_json_schema(),
            },
        }

        for attempt in range(MAX_ATTEMPTS):
            try:
                response = httpx.post(
                    url,
                    headers={"x-goog-api-key": self.key},
                    json=body,
                    timeout=30.0,
                    follow_redirects=False,
                )

                response.raise_for_status()

            except httpx.HTTPStatusError as error:
                record_usage(self.usage, success=False)
                status = error.response.status_code

                if status not in RETRYABLE_STATUS or attempt == MAX_ATTEMPTS - 1:
                    raise LLMError(f"Gemini HTTP {status}") from None

                delay = 2**attempt
                retry_after = error.response.headers.get("Retry-After")

                if retry_after:
                    if (
                        not retry_after.isdecimal()
                        or len(retry_after) > 3
                        or int(retry_after) > 10
                    ):
                        raise LLMError(
                            f"Gemini HTTP {status}: retry deferred"
                        ) from None

                    delay = max(delay, int(retry_after))

                time.sleep(delay)
                continue

            except httpx.RequestError:
                record_usage(self.usage, success=False)

                raise LLMError("Gemini connection failed") from None

            metadata = None
            success = False

            try:
                data = response.json()
                metadata = data.get("usageMetadata")
                candidate = data["candidates"][0]

                if candidate.get("finishReason") != "STOP":
                    raise LLMError("Incomplete model response")

                text = candidate["content"]["parts"][0]["text"]

                result = schema.model_validate_json(text)
                success = True

                return result

            except (
                AttributeError,
                KeyError,
                IndexError,
                TypeError,
                ValidationError,
                ValueError,
            ):
                raise LLMError("Invalid model response") from None

            finally:
                record_usage(
                    self.usage,
                    success=success,
                    metadata=metadata,
                )

        raise LLMError("Gemini retry budget exhausted")
