import pytest

from govbridge.planning.ai_agents import assess_documents
from govbridge.planning.assessment import AgentAssessment
from govbridge.planning.intent import (
    CitizenIntent,
    TravelConstraints,
)


class FakeClient:
    def generate(self, prompt, schema):
        return schema(
            selected=(),
            assessment="UNKNOWN",
            reason="Document requirements need verification",
        )


def test_retained_assessment():
    intent = CitizenIntent(
        goal="Synthetic journey",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-15",
            travel="both",
        ),
    )

    result = assess_documents(intent, FakeClient())

    assert result.steps == ()
    assert result.assessment.worker == "documents"
    assert result.assessment.assessment == "UNKNOWN"
    assert result.assessment.verified is False
    assert result.assessment.provenance == "AI_GENERATED"
    assert result.assessment.reason


def test_ai_cannot_claim_verified():
    with pytest.raises(ValueError):
        AgentAssessment(
            worker="documents",
            assessment="UNKNOWN",
            reason="Unverified assessment",
            verified=True,
        )
