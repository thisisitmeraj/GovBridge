import pytest

from govbridge.adapters.contracts import OperationRequest
from govbridge.planning.graph import DependencyPlan, PlanStep
from govbridge.planning.intent import CitizenIntent, TravelConstraints
from govbridge.planning.travel_policy import validate_travel_plan
from govbridge.planning.validator import PlanValidationError


def make_plan(
    provider="ksrtc",
    operation="search_routes",
    travel="bus",
    review=True,
    connected=True,
):
    steps = [
        PlanStep(
            id="transport",
            kind="provider",
            operation=OperationRequest(
                provider=provider,
                operation=operation,
            ),
            reason="Discover transport",
        )
    ]

    if review:
        steps.append(
            PlanStep(
                id="review",
                kind="review",
                dependencies=("transport",) if connected else (),
                reason="Citizen review",
            )
        )

    return DependencyPlan(
        intent=CitizenIntent(
            goal="Plan journey",
            domain="travel",
            constraints=TravelConstraints(
                origin="Bengaluru",
                destination="Ooty",
                departure_date="2099-01-01",
                travel=travel,
            ),
        ),
        steps=tuple(steps),
    )


def test_valid_bus_plan():
    result = validate_travel_plan(make_plan())
    assert result.order == ("transport", "review")


def test_valid_rail_plan():
    result = validate_travel_plan(make_plan(provider="irctc", travel="rail"))
    assert result.order == ("transport", "review")


@pytest.mark.parametrize(
    "fields",
    [
        {"provider": "irctc"},
        {"travel": "rail"},
        {"operation": "book"},
        {"operation": "cancel"},
        {"operation": "track_booking"},
        {"operation": "quote_fare"},
        {"provider": "tn_epass", "operation": "apply"},
        {"review": False},
        {"connected": False},
    ],
)
def test_invalid_travel_plan(fields):
    with pytest.raises(PlanValidationError):
        validate_travel_plan(make_plan(**fields))
