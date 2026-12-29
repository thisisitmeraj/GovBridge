import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .repository import WorkflowIntegrityError


class HandoffEvidence(BaseModel):
    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
    )

    step_id: str = Field(min_length=1, max_length=64)
    attempt_id: str = Field(min_length=1, max_length=64)
    action_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    acknowledged_at: int = Field(ge=0)
    external_completion_verified: Literal[False]


def parse_validation_evidence(payload: str) -> list[dict]:
    try:
        data = json.loads(payload)

        if not isinstance(data, list) or not 1 <= len(data) <= 50:
            raise ValueError("Invalid evidence collection")

        return [HandoffEvidence.model_validate(item).model_dump() for item in data]

    except (ValueError, TypeError, ValidationError):
        raise WorkflowIntegrityError("Malformed validation evidence") from None


def parse_action_evidence(payload: str) -> dict:
    try:
        data = json.loads(payload)

        if not isinstance(data, dict):
            raise TypeError("Invalid action object")

        if not isinstance(data.get("operation"), dict):
            raise TypeError("Invalid operation")

        if not isinstance(data.get("capability"), dict):
            raise TypeError("Invalid capability")

        if data.get("data_fields_shared") != []:
            raise ValueError("Unsupported data sharing")

        return data

    except (ValueError, TypeError):
        raise WorkflowIntegrityError("Malformed action evidence") from None
