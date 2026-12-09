from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from govbridge.adapters.contracts import OperationRequest, OperationResult
from govbridge.adapters.registry import execute_operation
from govbridge.capabilities import capabilities


@pytest.mark.parametrize(
    "field,value",
    [
        ("mode", "LIVE"),
        ("url", "https://example.org"),
        ("approved", True),
        ("token", "synthetic-secret"),
        ("credentials", {"password": "synthetic"}),
    ],
)
def test_reject_injected_fields(field, value):
    with pytest.raises(ValidationError):
        OperationRequest(
            provider="ksrtc",
            operation="book",
            **{field: value},
        )


@pytest.mark.parametrize(
    "operation",
    ["../book", "BOOK", "", "book;cancel", "a" * 65],
)
def test_reject_invalid_operations(operation):
    with pytest.raises(ValidationError):
        OperationRequest(
            provider="ksrtc",
            operation=operation,
        )


def test_reject_mismatched_capability():
    request = OperationRequest(
        provider="ksrtc",
        operation="search_routes",
    )

    with pytest.raises(ValidationError):
        OperationResult(
            request=request,
            capability=capabilities("irctc", "search_routes"),
            outcome="AWAITING_USER",
            observed_at=datetime.now(UTC),
            message="Invalid capability",
        )


@pytest.mark.parametrize(
    "operation,outcome",
    [
        ("api_book", "AWAITING_USER"),
        ("search_routes", "UNAVAILABLE"),
    ],
)
def test_reject_inconsistent_outcome(operation, outcome):
    with pytest.raises(ValidationError):
        OperationResult(
            request=OperationRequest(
                provider="ksrtc",
                operation=operation,
            ),
            capability=capabilities("ksrtc", operation),
            outcome=outcome,
            observed_at=datetime.now(UTC),
            message="Invalid outcome",
        )


def test_request_is_immutable():
    request = OperationRequest(
        provider="ksrtc",
        operation="search_routes",
    )

    with pytest.raises(ValidationError):
        request.operation = "book"


def test_result_is_immutable():
    result = execute_operation(
        OperationRequest(
            provider="ksrtc",
            operation="api_book",
        )
    )

    with pytest.raises(ValidationError):
        result.outcome = "AWAITING_USER"


def test_reject_naive_timestamp():
    with pytest.raises(ValidationError):
        OperationResult(
            request=OperationRequest(
                provider="ksrtc",
                operation="search_routes",
            ),
            capability=capabilities("ksrtc", "search_routes"),
            outcome="AWAITING_USER",
            observed_at=datetime(2026, 12, 9),
            message="Invalid timestamp",
        )
