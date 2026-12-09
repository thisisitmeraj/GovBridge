"""Shared provider adapter with fail-closed capability enforcement."""

from datetime import UTC, datetime

from govbridge.capabilities import capabilities

from .contracts import OperationRequest, OperationResult, Provider


class BaseAdapter:
    def __init__(self, provider: Provider) -> None:
        self.provider = provider

    def execute(self, request: OperationRequest) -> OperationResult:
        if request.provider != self.provider:
            raise ValueError("Request provider does not match adapter")

        capability = capabilities(
            self.provider,
            request.operation,
        )

        if capability.mode == "ASSISTED":
            outcome = "AWAITING_USER"
            message = "Continue manually on the approved official portal."
        elif capability.mode == "UNAVAILABLE":
            outcome = "UNAVAILABLE"
            message = "No authorized integration is available."
        else:
            raise ValueError("Unsupported integration mode")

        return OperationResult(
            request=request,
            capability=capability,
            outcome=outcome,
            observed_at=datetime.now(UTC),
            message=message,
        )
