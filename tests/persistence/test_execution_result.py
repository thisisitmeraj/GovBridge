from datetime import datetime

import pytest

from govbridge.adapters.contracts import OperationRequest
from govbridge.adapters.registry import execute_operation
from govbridge.persistence.dispatch import DispatchResult
from govbridge.persistence.execution_result import (
    InvalidProviderResult,
    validate_provider_result,
)

PROVIDERS = [
    ("ksrtc", "search_routes"),
    ("tnstc_setc", "search_routes"),
    ("irctc", "search_routes"),
    ("digilocker", "review_documents"),
    ("tn_epass", "check_requirement"),
]


def make_dispatch(provider, operation):
    return DispatchResult(
        attempt_id="test_attempt",
        workflow_id="test_workflow",
        revision=1,
        step_id="test_step",
        operation=OperationRequest(
            provider=provider,
            operation=operation,
        ),
        action_hash="a" * 64,
    )


@pytest.mark.parametrize("provider,operation", PROVIDERS)
def test_valid_provider_result(provider, operation):
    dispatch = make_dispatch(provider, operation)

    result = execute_operation(dispatch.operation)

    validated = validate_provider_result(dispatch, result)

    assert validated.outcome == "AWAITING_USER"
    assert validated.capability.mode == "ASSISTED"
    assert validated == result


@pytest.fixture
def response():
    dispatch = make_dispatch("ksrtc", "search_routes")

    return dispatch, execute_operation(dispatch.operation)


def test_invalid_response_type(response):
    dispatch, _ = response

    with pytest.raises(InvalidProviderResult):
        validate_provider_result(dispatch, {})


def test_wrong_provider(response):
    dispatch, _ = response

    result = execute_operation(
        OperationRequest(
            provider="irctc",
            operation="search_routes",
        )
    )

    with pytest.raises(InvalidProviderResult):
        validate_provider_result(dispatch, result)


def test_wrong_operation(response):
    dispatch, _ = response

    result = execute_operation(
        OperationRequest(
            provider="ksrtc",
            operation="get_schedules",
        )
    )

    with pytest.raises(InvalidProviderResult):
        validate_provider_result(dispatch, result)


def test_wrong_capability(response):
    dispatch, result = response

    changed = result.model_copy(
        update={
            "capability": result.capability.model_copy(
                update={"url": "https://example.com"}
            )
        }
    )

    with pytest.raises(InvalidProviderResult):
        validate_provider_result(dispatch, changed)


@pytest.mark.parametrize(
    "outcome",
    ["UNAVAILABLE", "SUCCEEDED", "FAILED"],
)
def test_invalid_outcome(response, outcome):
    dispatch, result = response

    changed = result.model_copy(update={"outcome": outcome})

    with pytest.raises(InvalidProviderResult):
        validate_provider_result(dispatch, changed)


def test_invalid_provenance(response):
    dispatch, result = response

    changed = result.model_copy(update={"provenance": "UNVERIFIED"})

    with pytest.raises(InvalidProviderResult):
        validate_provider_result(dispatch, changed)


def test_naive_timestamp(response):
    dispatch, result = response

    changed = result.model_copy(update={"observed_at": datetime(2099, 1, 15)})

    with pytest.raises(InvalidProviderResult):
        validate_provider_result(dispatch, changed)


def test_capability_disabled(response, monkeypatch):
    from govbridge.persistence import execution_result

    dispatch, result = response

    monkeypatch.setattr(
        execution_result,
        "capabilities",
        lambda *_: result.capability.model_copy(update={"mode": "UNAVAILABLE"}),
    )

    with pytest.raises(InvalidProviderResult):
        validate_provider_result(dispatch, result)
