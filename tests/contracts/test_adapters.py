import pytest
from pydantic import ValidationError

from govbridge.adapters.base import BaseAdapter
from govbridge.adapters.contracts import OperationRequest


@pytest.mark.parametrize(
    "provider,operation",
    [
        ("ksrtc", "search_routes"),
        ("tnstc_setc", "search_routes"),
        ("irctc", "search_routes"),
        ("digilocker", "review_documents"),
        ("tn_epass", "check_requirement"),
    ],
)
def test_assisted_operations(provider, operation):
    adapter = BaseAdapter(provider)
    request = OperationRequest(
        provider=provider,
        operation=operation,
    )

    result = adapter.execute(request)

    assert result.outcome == "AWAITING_USER"
    assert result.capability.mode == "ASSISTED"
    assert result.capability.url.startswith("https://")
    assert result.observed_at.utcoffset() is not None
    assert result.provenance == "LOCAL_CAPABILITY_REGISTRY"


@pytest.mark.parametrize(
    "provider",
    ["ksrtc", "tnstc_setc", "irctc", "digilocker", "tn_epass"],
)
def test_unauthorized_operations(provider):
    adapter = BaseAdapter(provider)
    request = OperationRequest(
        provider=provider,
        operation="api_book",
    )

    result = adapter.execute(request)

    assert result.outcome == "UNAVAILABLE"
    assert result.capability.url is None


def test_provider_mismatch():
    adapter = BaseAdapter("ksrtc")

    request = OperationRequest(
        provider="irctc",
        operation="search_routes",
    )

    with pytest.raises(ValueError):
        adapter.execute(request)


@pytest.mark.parametrize("operator", ["TNSTC", "SETC"])
def test_tamil_nadu_operator_identity(operator):
    request = OperationRequest(
        provider="tnstc_setc",
        operation="search_routes",
        operator=operator,
    )

    result = BaseAdapter("tnstc_setc").execute(request)

    assert result.request.operator == operator


def test_invalid_operator():
    with pytest.raises(ValidationError):
        OperationRequest(
            provider="ksrtc",
            operation="search_routes",
            operator="SETC",
        )


def test_unknown_provider():
    with pytest.raises(ValidationError):
        OperationRequest(
            provider="unknown",
            operation="search_routes",
        )


def test_caller_cannot_override_permissions():
    with pytest.raises(ValidationError):
        OperationRequest(
            provider="ksrtc",
            operation="book",
            mode="LIVE",
        )
