"""Common contracts for provider-independent operations."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from govbridge.capabilities import Capability, capabilities

Provider = Literal[
    "ksrtc",
    "tnstc_setc",
    "irctc",
    "digilocker",
    "tn_epass",
]

Operator = Literal["KSRTC", "TNSTC", "SETC", "IRCTC"]

Outcome = Literal["AWAITING_USER", "UNAVAILABLE"]


class OperationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: Provider
    operation: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_]*$",
    )
    operator: Operator | None = None

    @model_validator(mode="after")
    def validate_operator(self) -> Self:
        allowed = {
            "ksrtc": {"KSRTC"},
            "tnstc_setc": {"TNSTC", "SETC"},
            "irctc": {"IRCTC"},
        }

        if self.operator is not None and self.operator not in allowed.get(
            self.provider, set()
        ):
            raise ValueError("Operator does not match provider")

        return self


class OperationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request: OperationRequest
    capability: Capability
    outcome: Outcome
    observed_at: datetime
    provenance: Literal["LOCAL_CAPABILITY_REGISTRY"] = "LOCAL_CAPABILITY_REGISTRY"
    message: str

    @model_validator(mode="after")
    def validate_result(self) -> Self:
        expected = capabilities(
            self.request.provider,
            self.request.operation,
        )

        if self.capability != expected:
            raise ValueError("Capability does not match registry")

        if expected.mode not in {"ASSISTED", "UNAVAILABLE"}:
            raise ValueError("Integration mode is not supported")

        expected_outcome = (
            "AWAITING_USER" if expected.mode == "ASSISTED" else "UNAVAILABLE"
        )

        if self.outcome != expected_outcome:
            raise ValueError("Outcome does not match capability mode")

        if self.observed_at.utcoffset() is None:
            raise ValueError("Timestamp must include timezone")

        return self
