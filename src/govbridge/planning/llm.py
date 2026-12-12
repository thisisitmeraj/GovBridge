from typing import Protocol

from pydantic import BaseModel


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    def generate(
        self,
        prompt: str,
        schema: type[BaseModel],
    ) -> BaseModel: ...
