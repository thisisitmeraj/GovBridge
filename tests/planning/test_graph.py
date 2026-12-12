import pytest
from pydantic import ValidationError

from govbridge.planning.graph import DependencyPlan, PlanStep
from govbridge.planning.intent import CitizenIntent, TravelConstraints


def make_plan(**kwargs):
    data = {
        "intent": CitizenIntent(
            goal="Plan a journey",
            domain="travel",
            constraints=TravelConstraints(),
        ),
        "steps": (
            PlanStep(
                id="transport",
                kind="provider",
                reason="Discover transport options",
            ),
            PlanStep(
                id="review",
                kind="review",
                dependencies=("transport",),
                reason="Review journey options",
            ),
        ),
    }
    data.update(kwargs)
    return DependencyPlan(**data)


def test_plan_contract():
    plan = make_plan()

    assert len(plan.steps) == 2
    assert plan.steps[1].dependencies == ("transport",)
    assert plan.actionable is False


def test_default_approval():
    assert make_plan().steps[0].requires_approval is True


@pytest.mark.parametrize(
    "fields",
    [
        {"steps": ()},
        {"actionable": True},
        {"approved": True},
    ],
)
def test_invalid_plan(fields):
    with pytest.raises(ValidationError):
        make_plan(**fields)


def test_invalid_step_id():
    with pytest.raises(ValidationError):
        PlanStep(
            id="Invalid ID",
            kind="review",
            reason="Review",
        )
