import pytest

from govbridge.planning.ai_agents import (
    ai_document_agent,
    ai_permit_agent,
    ai_transport_agent,
)
from govbridge.planning.intent import (
    CitizenIntent,
    TravelConstraints,
)
from govbridge.planning.llm import LLMError


class FakeClient:
    def __init__(self, selected=()):
        self.selected = selected
        self.calls = []

    def generate(self, prompt, schema):
        self.calls.append(prompt)

        return schema(
            selected=self.selected,
            assessment="UNKNOWN",
            reason="Official verification required",
        )


@pytest.fixture
def intent():
    return CitizenIntent(
        goal="Synthetic journey",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-01",
            travel="both",
        ),
    )


def test_transport_agent(intent):
    client = FakeClient(
        (
            "ksrtc_search_routes",
            "tnstc_setc_search_routes",
            "irctc_search_routes",
        )
    )

    steps = ai_transport_agent(intent, client)

    assert len(steps) == 3
    assert len(client.calls) == 1
    assert all(step.requires_approval for step in steps)


def test_incomplete_transport(intent):
    client = FakeClient(("ksrtc_search_routes",))

    with pytest.raises(LLMError, match="Incomplete"):
        ai_transport_agent(intent, client)


def test_unauthorized_operation(intent):
    client = FakeClient(("irctc_book",))

    with pytest.raises(LLMError, match="unsupported"):
        ai_transport_agent(intent, client)


def test_duplicate_proposals(intent):
    client = FakeClient(("ksrtc_search_routes", "ksrtc_search_routes"))

    with pytest.raises(LLMError, match="Duplicate"):
        ai_transport_agent(intent, client)


def test_document_agent(intent):
    client = FakeClient()

    assert ai_document_agent(intent, client) == ()
    assert len(client.calls) == 1


def test_document_access_blocked(intent):
    client = FakeClient(("digilocker_review_documents",))

    with pytest.raises(LLMError):
        ai_document_agent(intent, client)


def test_permit_agent(intent):
    client = FakeClient(("tn_epass_check_requirement",))

    steps = ai_permit_agent(intent, client)

    assert len(steps) == 1
    assert steps[0].operation.provider == "tn_epass"


def test_permit_check_cannot_be_removed(intent):
    steps = ai_permit_agent(intent, FakeClient())

    assert len(steps) == 1


def test_raw_goal_not_shared(intent):
    client = FakeClient()

    ai_document_agent(intent, client)

    assert intent.goal not in client.calls[0]
