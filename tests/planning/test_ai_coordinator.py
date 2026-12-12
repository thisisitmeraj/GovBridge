from threading import Barrier

import pytest

from govbridge.planning.ai_coordinator import coordinate_ai
from govbridge.planning.intent import (
    CitizenIntent,
    TravelConstraints,
)
from govbridge.planning.llm import LLMError
from govbridge.planning.validator import PlanValidationError


class ConcurrentClient:
    def __init__(self):
        self.barrier = Barrier(3, timeout=5)

    def generate(self, prompt, schema):
        self.barrier.wait()

        selected = ()

        if "You are the transport" in prompt:
            selected = (
                "ksrtc_search_routes",
                "tnstc_setc_search_routes",
                "irctc_search_routes",
            )

        elif "You are the permit" in prompt:
            selected = ("tn_epass_check_requirement",)

        return schema(
            selected=selected,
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


def test_combined_plan(intent):
    result = coordinate_ai(
        intent,
        ConcurrentClient(),
        allow_external=True,
    )

    assert len(result.plan.steps) == 6
    assert len(result.activity) == 3
    assert result.plan.actionable is False
    assert result.graph.order[-1] == "review"


def test_concurrent_workers(intent):
    result = coordinate_ai(
        intent,
        ConcurrentClient(),
        allow_external=True,
    )

    latest_start = max(event.started_ns for event in result.activity)

    earliest_finish = min(event.finished_ns for event in result.activity)

    assert latest_start < earliest_finish


def test_external_inference_blocked(intent):
    with pytest.raises(LLMError, match="not authorized"):
        coordinate_ai(intent, ConcurrentClient())


def test_incomplete_intent():
    intent = CitizenIntent(
        goal="Incomplete journey",
        domain="travel",
        constraints=TravelConstraints(),
    )

    with pytest.raises(PlanValidationError):
        coordinate_ai(
            intent,
            ConcurrentClient(),
            allow_external=True,
        )


def test_worker_failure(intent):
    class FailingClient:
        def generate(self, prompt, schema):
            raise LLMError("Inference failed")

    with pytest.raises(LLMError, match="Inference failed"):
        coordinate_ai(
            intent,
            FailingClient(),
            allow_external=True,
        )


def test_all_assessments_retained(intent):
    result = coordinate_ai(
        intent,
        ConcurrentClient(),
        allow_external=True,
    )

    assert len(result.assessments) == 3

    assert {a.worker for a in result.assessments} == {
        "transport",
        "documents",
        "permit",
    }

    assert all(a.verified is False for a in result.assessments)

    assert all(a.provenance == "AI_GENERATED" for a in result.assessments)


def test_assessments_cannot_authorize_plan(intent):
    result = coordinate_ai(
        intent,
        ConcurrentClient(),
        allow_external=True,
    )

    assert result.plan.actionable is False

    assert all(
        step.requires_approval for step in result.plan.steps if step.kind == "provider"
    )


def test_inference_call_accounting(intent):
    result = coordinate_ai(
        intent,
        ConcurrentClient(),
        allow_external=True,
    )

    assert result.inference_calls == 3


def test_budget_resets_between_runs(intent):
    for _ in range(2):
        result = coordinate_ai(
            intent,
            ConcurrentClient(),
            allow_external=True,
        )

        assert result.inference_calls == 3


def test_worker_cannot_exceed_budget(intent, monkeypatch):
    from govbridge.planning import ai_coordinator

    original = ai_coordinator.assess_transport

    def excessive_worker(intent, client):
        result = original(intent, client)
        original(intent, client)
        return result

    monkeypatch.setattr(
        ai_coordinator,
        "assess_transport",
        excessive_worker,
    )

    with pytest.raises(LLMError, match="budget exhausted"):
        coordinate_ai(
            intent,
            ConcurrentClient(),
            allow_external=True,
        )
