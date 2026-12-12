from threading import Barrier

import pytest

from govbridge.planning import coordinator
from govbridge.planning.intent import CitizenIntent, TravelConstraints
from govbridge.planning.validator import PlanValidationError


def make_intent(travel="both"):
    return CitizenIntent(
        goal="Plan my journey",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-01",
            travel=travel,
        ),
    )


def test_combined_plan():
    result = coordinator.coordinate(make_intent())

    assert len(result.plan.steps) == 6
    assert len(result.activity) == 3
    assert result.plan.actionable is False
    assert result.graph.order[-2:] == ("validate", "review")


def test_parallel_workers(monkeypatch):
    barrier = Barrier(3, timeout=5)

    def wrap(worker):
        def synchronized(intent):
            barrier.wait()
            return worker(intent)

        return synchronized

    for name in (
        "transport_agent",
        "document_agent",
        "permit_agent",
    ):
        monkeypatch.setattr(
            coordinator,
            name,
            wrap(getattr(coordinator, name)),
        )

    result = coordinator.coordinate(make_intent())

    latest_start = max(event.started_ns for event in result.activity)

    earliest_finish = min(event.finished_ns for event in result.activity)

    assert latest_start < earliest_finish


def test_worker_failure(monkeypatch):
    def fail(intent):
        raise RuntimeError("Worker failed")

    monkeypatch.setattr(
        coordinator,
        "transport_agent",
        fail,
    )

    with pytest.raises(RuntimeError):
        coordinator.coordinate(make_intent())


def test_incomplete_intent():
    intent = CitizenIntent(
        goal="Travel",
        domain="travel",
        constraints=TravelConstraints(),
    )

    with pytest.raises(PlanValidationError):
        coordinator.coordinate(intent)


def test_bus_only():
    result = coordinator.coordinate(make_intent("bus"))

    providers = {
        step.operation.provider
        for step in result.plan.steps
        if step.operation is not None
    }

    assert "irctc" not in providers
    assert "ksrtc" in providers
