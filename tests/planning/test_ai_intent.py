import pytest

from govbridge.planning.ai_intent import interpret_ai
from govbridge.planning.llm import LLMError


class FakeClient:
    def __init__(self, **overrides):
        self.data = {
            "domain": "travel",
            "origin": "Bengaluru",
            "destination": "Ooty",
            "departure_date": "2099-01-01",
            "travel": "bus",
            "ambiguous": False,
        }
        self.data.update(overrides)

    def generate(self, prompt, schema):
        return schema.model_validate(self.data)


def test_complete_intent():
    result = interpret_ai(
        "Plan a bus journey",
        FakeClient(),
        allow_external=True,
    )

    assert result.status == "READY"
    assert result.intent.constraints.origin == "blr"
    assert result.actionable is False


def test_missing_date():
    result = interpret_ai(
        "Plan a journey",
        FakeClient(departure_date=None),
        allow_external=True,
    )

    assert result.status == "NEEDS_CLARIFICATION"


def test_ambiguity():
    result = interpret_ai(
        "Unclear journey",
        FakeClient(ambiguous=True),
        allow_external=True,
    )

    assert result.status == "NEEDS_CLARIFICATION"


def test_unsupported_domain():
    result = interpret_ai(
        "Unsupported request",
        FakeClient(domain="unsupported"),
        allow_external=True,
    )

    assert result.status == "INVALID"


def test_invalid_location():
    result = interpret_ai(
        "Plan journey",
        FakeClient(destination="UnknownCity"),
        allow_external=True,
    )

    assert result.status == "NEEDS_CLARIFICATION"


def test_external_inference_blocked():
    with pytest.raises(LLMError):
        interpret_ai("Plan journey", FakeClient())


def test_budget_and_passengers():
    result = interpret_ai(
        "Plan journey for two passengers",
        FakeClient(passengers=2, budget_minor=150000),
        allow_external=True,
    )

    assert result.intent.constraints.passengers == 2
    assert result.intent.constraints.budget_minor == 150000
