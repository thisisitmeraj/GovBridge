import pytest

from govbridge.adapters.contracts import OperationRequest
from govbridge.planning.graph import DependencyPlan, PlanStep
from govbridge.planning.intent import CitizenIntent, TravelConstraints
from govbridge.planning.validator import (
    PlanValidationError,
    validate_plan,
)


def make_step(
    id="transport",
    kind="provider",
    provider="ksrtc",
    operation="search_routes",
    dependencies=(),
    approval=True,
):
    return PlanStep(
        id=id,
        kind=kind,
        operation=(
            OperationRequest(
                provider=provider,
                operation=operation,
            )
            if operation is not None
            else None
        ),
        dependencies=dependencies,
        reason="Test planning step",
        requires_approval=approval,
    )


def make_plan(*steps, complete=True):
    constraints = (
        TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-01",
            travel="both",
        )
        if complete
        else TravelConstraints()
    )

    return DependencyPlan(
        intent=CitizenIntent(
            goal="Plan journey",
            domain="travel",
            constraints=constraints,
        ),
        steps=steps,
    )


def test_parallel_batches():
    plan = make_plan(
        make_step(),
        make_step(
            id="permit",
            provider="tn_epass",
            operation="check_requirement",
        ),
        make_step(
            id="review",
            kind="review",
            operation=None,
            dependencies=("transport", "permit"),
        ),
    )

    result = validate_plan(plan)

    assert result.batches == (
        ("permit", "transport"),
        ("review",),
    )
    assert result.order == (
        "permit",
        "transport",
        "review",
    )


def test_incomplete_intent():
    with pytest.raises(PlanValidationError):
        validate_plan(make_plan(make_step(), complete=False))


def test_duplicate_ids():
    with pytest.raises(PlanValidationError):
        validate_plan(make_plan(make_step(), make_step()))


def test_cycle():
    plan = make_plan(
        make_step(id="a", dependencies=("b",)),
        make_step(id="b", dependencies=("a",)),
    )

    with pytest.raises(PlanValidationError):
        validate_plan(plan)


@pytest.mark.parametrize(
    "fields",
    [
        {"dependencies": ("missing",)},
        {"dependencies": ("transport",)},
        {"dependencies": ("missing", "missing")},
        {"operation": None},
        {"operation": "unknown_operation"},
        {"operation": "api_book"},
        {"operation": "book", "approval": False},
        {"approval": False},
        {"kind": "review"},
        {"kind": "validation"},
    ],
)
def test_invalid_steps(fields):
    with pytest.raises(PlanValidationError):
        validate_plan(make_plan(make_step(**fields)))


def test_assisted_booking_proposal():
    plan = make_plan(make_step(operation="book", approval=True))

    assert validate_plan(plan).order == ("transport",)
    assert plan.actionable is False
