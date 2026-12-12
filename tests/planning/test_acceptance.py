import pytest

from govbridge.adapters.contracts import OperationRequest
from govbridge.planning.graph import DependencyPlan, PlanStep
from govbridge.planning.intent import CitizenIntent, TravelConstraints
from govbridge.planning.travel_policy import validate_travel_plan
from govbridge.planning.validator import PlanValidationError


def provider_step(id, provider, operation, dependencies=()):
    return PlanStep(
        id=id,
        kind="provider",
        operation=OperationRequest(
            provider=provider,
            operation=operation,
        ),
        dependencies=dependencies,
        reason="Synthetic acceptance scenario",
        requires_approval=True,
    )


def review_step(*dependencies, approval=True):
    return PlanStep(
        id="review",
        kind="review",
        dependencies=dependencies,
        reason="Citizen review",
        requires_approval=approval,
    )


def make_plan(*steps, travel="both"):
    return DependencyPlan(
        intent=CitizenIntent(
            goal="Synthetic journey acceptance test",
            domain="travel",
            constraints=TravelConstraints(
                origin="Bengaluru",
                destination="Ooty",
                departure_date="2099-01-15",
                travel=travel,
            ),
        ),
        steps=steps,
    )


def test_direct_bus():
    plan = make_plan(
        provider_step("bus", "ksrtc", "search_routes"),
        review_step("bus"),
        travel="bus",
    )

    assert validate_travel_plan(plan).order == (
        "bus",
        "review",
    )


def test_connected_bus_bus():
    plan = make_plan(
        provider_step("first_leg", "ksrtc", "search_routes"),
        provider_step(
            "second_leg",
            "tnstc_setc",
            "search_routes",
            ("first_leg",),
        ),
        review_step("second_leg"),
        travel="bus",
    )

    assert validate_travel_plan(plan).batches == (
        ("first_leg",),
        ("second_leg",),
        ("review",),
    )


def test_connected_rail_bus():
    plan = make_plan(
        provider_step("rail", "irctc", "search_routes"),
        provider_step(
            "bus",
            "tnstc_setc",
            "search_routes",
            ("rail",),
        ),
        review_step("bus"),
    )

    assert validate_travel_plan(plan).order == (
        "rail",
        "bus",
        "review",
    )


def test_document_permit_dependencies():
    plan = make_plan(
        provider_step("bus", "ksrtc", "search_routes"),
        provider_step(
            "permit",
            "tn_epass",
            "check_requirement",
        ),
        provider_step(
            "documents",
            "digilocker",
            "review_documents",
            ("permit",),
        ),
        review_step("bus", "documents"),
        travel="bus",
    )

    assert validate_travel_plan(plan).batches == (
        ("bus", "permit"),
        ("documents",),
        ("review",),
    )

    assert plan.actionable is False


def test_missing_requested_mode():
    plan = make_plan(
        provider_step("bus", "ksrtc", "search_routes"),
        review_step("bus"),
    )

    with pytest.raises(
        PlanValidationError,
        match="Incomplete transport discovery",
    ):
        validate_travel_plan(plan)


def test_review_approval_bypass():
    plan = make_plan(
        provider_step("bus", "ksrtc", "search_routes"),
        review_step("bus", approval=False),
        travel="bus",
    )

    with pytest.raises(
        PlanValidationError,
        match="Citizen approval required",
    ):
        validate_travel_plan(plan)


def test_disconnected_permit_check():
    plan = make_plan(
        provider_step("bus", "ksrtc", "search_routes"),
        provider_step(
            "permit",
            "tn_epass",
            "check_requirement",
        ),
        review_step("bus"),
        travel="bus",
    )

    with pytest.raises(PlanValidationError):
        validate_travel_plan(plan)


@pytest.mark.parametrize(
    ("provider", "operation"),
    [
        ("ksrtc", "book"),
        ("tnstc_setc", "cancel"),
        ("irctc", "book"),
        ("tn_epass", "apply"),
        ("digilocker", "api_retrieve_document"),
    ],
)
def test_consequential_operations_blocked(provider, operation):
    plan = make_plan(
        provider_step("bus", "ksrtc", "search_routes"),
        provider_step("rail", "irctc", "search_routes"),
        provider_step("unsafe", provider, operation),
        review_step("bus", "rail", "unsafe"),
    )

    with pytest.raises(PlanValidationError):
        validate_travel_plan(plan)
