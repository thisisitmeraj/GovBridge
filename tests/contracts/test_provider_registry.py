import pytest

from govbridge.adapters.contracts import OperationRequest
from govbridge.adapters.registry import (
    execute_operation,
    get_adapter,
    list_providers,
)
from govbridge.capabilities import REGISTRY


def test_all_providers_registered():
    assert set(list_providers()) == {
        "ksrtc",
        "tnstc_setc",
        "irctc",
        "digilocker",
        "tn_epass",
    }


@pytest.mark.parametrize("capability", REGISTRY)
def test_registered_operation(capability):
    request = OperationRequest(
        provider=capability.provider,
        operation=capability.operation,
    )

    result = execute_operation(request)

    assert result.capability == capability
    assert result.request == request

    expected = "AWAITING_USER" if capability.mode == "ASSISTED" else "UNAVAILABLE"

    assert result.outcome == expected


@pytest.mark.parametrize("provider", list_providers())
def test_unknown_operation(provider):
    result = execute_operation(
        OperationRequest(
            provider=provider,
            operation="unsupported_operation",
        )
    )

    assert result.outcome == "UNAVAILABLE"
    assert result.capability.url is None


@pytest.mark.parametrize("operator", ["TNSTC", "SETC"])
def test_operator_preserved(operator):
    result = execute_operation(
        OperationRequest(
            provider="tnstc_setc",
            operation="search_routes",
            operator=operator,
        )
    )

    assert result.request.operator == operator


def test_unknown_provider_rejected():
    with pytest.raises(ValueError):
        get_adapter("unknown")
