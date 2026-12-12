import pytest

from govbridge.planning.agents import (
    document_agent,
    permit_agent,
    transport_agent,
)
from govbridge.planning.intent import CitizenIntent, TravelConstraints


def make_intent(travel="both", destination="Ooty"):
    return CitizenIntent(
        goal="Plan my journey",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination=destination,
            departure_date="2099-01-01",
            travel=travel,
        ),
    )


@pytest.mark.parametrize(
    ("travel", "expected"),
    [
        ("bus", {"ksrtc", "tnstc_setc"}),
        ("rail", {"irctc"}),
        ("both", {"ksrtc", "tnstc_setc", "irctc"}),
    ],
)
def test_transport_agent(travel, expected):
    steps = transport_agent(make_intent(travel))

    assert {step.operation.provider for step in steps} == expected
    assert all(step.requires_approval for step in steps)


def test_document_agent():
    assert document_agent(make_intent()) == ()


def test_permit_agent():
    steps = permit_agent(make_intent())

    assert len(steps) == 1
    assert steps[0].operation.provider == "tn_epass"
    assert steps[0].operation.operation == "check_requirement"


def test_other_destination():
    assert permit_agent(make_intent(destination="Mysuru")) == ()


def test_unique_step_ids():
    steps = transport_agent(make_intent())
    assert len({step.id for step in steps}) == len(steps)
