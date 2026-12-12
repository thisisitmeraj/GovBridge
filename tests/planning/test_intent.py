import pytest
from pydantic import ValidationError

from govbridge.planning.intent import (
    CitizenIntent,
    TravelConstraints,
    assess_intent,
)


def make_intent(**kwargs):
    return CitizenIntent(
        goal="Plan my journey",
        domain="travel",
        constraints=TravelConstraints(**kwargs),
    )


def test_complete_intent():
    intent = make_intent(
        origin="Bengaluru",
        destination="Ooty",
        departure_date="2099-01-01",
        travel="both",
    )

    assert assess_intent(intent).status == "READY"


def test_missing_information():
    result = assess_intent(make_intent())

    assert result.status == "NEEDS_CLARIFICATION"
    assert len(result.missing_fields) == 4


def test_location_alias():
    intent = make_intent(origin="Bangalore")
    assert intent.constraints.origin == "blr"


def test_same_location():
    intent = make_intent(
        origin="Bangalore",
        destination="Bengaluru",
    )

    assert assess_intent(intent).status == "NEEDS_CLARIFICATION"


@pytest.mark.parametrize(
    "fields",
    [
        {"passengers": 0},
        {"budget_minor": -100},
        {"departure_date": "2000-01-01"},
        {"travel": "flight"},
        {"origin": "Unknown city"},
        {"approved": True},
        {"url": "https://example.com"},
    ],
)
def test_invalid_constraints(fields):
    with pytest.raises(ValidationError):
        make_intent(**fields)
