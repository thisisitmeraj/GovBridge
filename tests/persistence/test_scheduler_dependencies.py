import pytest
import test_concurrent_claims as fixtures

from govbridge.adapters.contracts import OperationRequest
from govbridge.persistence import consent, executor
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowIntegrityError,
    create_workflow,
)
from govbridge.persistence.scheduler import (
    discover_claims,
    execute_batch,
    run_worker,
)
from govbridge.persistence.states import WorkflowState
from govbridge.persistence.transitions import (
    DependencyIncomplete,
    transition_workflow,
)
from govbridge.planning.graph import DependencyPlan, PlanStep
from govbridge.planning.intent import CitizenIntent, TravelConstraints

OWNER = "owner1"


def provider_step(step_id, provider, dependencies=()):
    return PlanStep(
        id=step_id,
        kind="provider",
        operation=OperationRequest(
            provider=provider,
            operation="search_routes",
        ),
        dependencies=dependencies,
        reason="Synthetic connected journey",
        requires_approval=True,
    )


@pytest.fixture(name="connected")
def fixture_connected(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

    path = tmp_path / "connected.db"

    plan = DependencyPlan(
        intent=CitizenIntent(
            goal="Synthetic connected journey",
            domain="travel",
            constraints=TravelConstraints(
                origin="Bengaluru",
                destination="Ooty",
                departure_date="2099-01-15",
                travel="both",
            ),
        ),
        steps=(
            provider_step("rail", "irctc"),
            provider_step("bus", "tnstc_setc", ("rail",)),
            provider_step("alternative", "ksrtc"),
            PlanStep(
                id="review",
                kind="review",
                dependencies=("bus", "alternative"),
                reason="Citizen review",
                requires_approval=True,
            ),
        ),
    )

    with connect_database(path) as db:
        migrate(db)

        wid = create_workflow(db, OWNER, plan)

        transition_workflow(
            db,
            wid,
            OWNER,
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
        )

        for step in ("rail", "bus", "alternative"):
            fixtures.prepare_step(db, wid, step)

    return path, wid


def claim(db, wid, step):
    aid = fixtures.approve(db, wid, step)

    return claim_operation(db, wid, OWNER, step, aid)


def set_test_state(db, wid, step, state):
    # Test-only injection of a dependency outcome.
    # Never use this as a production completion mechanism.
    db.execute(
        "UPDATE workflow_steps SET state = ? WHERE workflow_id = ? AND step_id = ?",
        (state, wid, step),
    )


def test_independent_operations_discovered(connected):
    path, wid = connected

    with connect_database(path) as db:
        claim(db, wid, "rail")
        claim(db, wid, "alternative")

        attempts = discover_claims(db, wid, OWNER)

    assert {a.step_id for a in attempts} == {
        "rail",
        "alternative",
    }


@pytest.mark.parametrize(
    "state",
    [
        "PENDING",
        "AWAITING_APPROVAL",
        "RUNNING",
        "AWAITING_USER",
        "FAILED",
        "RECONCILIATION_REQUIRED",
        "CANCELLED",
    ],
)
def test_incomplete_dependency_blocks_claim(connected, state):
    path, wid = connected

    with connect_database(path) as db:
        claim(db, wid, "alternative")

        set_test_state(db, wid, "rail", state)

        aid = fixtures.approve(db, wid, "bus")

        with pytest.raises(DependencyIncomplete):
            claim_operation(db, wid, OWNER, "bus", aid)

        row = db.execute(
            "SELECT consumed_at FROM approvals WHERE id = ?",
            (aid,),
        ).fetchone()

        assert row[0] is None


def test_handoff_is_not_dependency_completion(
    connected,
):
    path, wid = connected

    with connect_database(path) as db:
        claim(db, wid, "rail")

    batch = execute_batch(path, wid, OWNER)

    assert batch.workers[0].result.state == ("AWAITING_USER")

    with connect_database(path) as db:
        aid = fixtures.approve(db, wid, "bus")

        with pytest.raises(DependencyIncomplete):
            claim_operation(db, wid, OWNER, "bus", aid)


def test_completed_dependency_allows_claim(
    connected,
):
    path, wid = connected

    with connect_database(path) as db:
        claim(db, wid, "alternative")

        set_test_state(db, wid, "rail", "COMPLETED")

        result = claim(db, wid, "bus")

        attempts = discover_claims(db, wid, OWNER)

    assert result.state == "CLAIMED"

    assert {a.step_id for a in attempts} == {
        "alternative",
        "bus",
    }


def test_dependency_changes_before_discovery(
    connected,
):
    path, wid = connected

    with connect_database(path) as db:
        set_test_state(db, wid, "rail", "COMPLETED")

        claim(db, wid, "bus")

        set_test_state(db, wid, "rail", "FAILED")

        assert discover_claims(db, wid, OWNER) == ()


def test_dependency_changes_after_discovery(connected, monkeypatch):
    path, wid = connected

    with connect_database(path) as db:
        set_test_state(db, wid, "rail", "COMPLETED")

        claim(db, wid, "bus")

        attempt = discover_claims(db, wid, OWNER)[0]

        set_test_state(db, wid, "rail", "FAILED")

    calls = []

    def tracked(operation):
        calls.append(operation)
        raise AssertionError("Blocked adapter must not execute")

    monkeypatch.setattr(executor, "execute_operation", tracked)

    result = run_worker(path, wid, OWNER, 1, attempt)

    assert result.status == "ERROR"
    assert result.result is None
    assert calls == []

    with connect_database(path) as db:
        state = db.execute(
            "SELECT state FROM execution_attempts WHERE id = ?",
            (attempt.attempt_id,),
        ).fetchone()[0]

        assert state == "CLAIMED"


def test_tampered_dependency_graph(connected):
    path, wid = connected

    with connect_database(path) as db:
        claim(db, wid, "rail")

        db.execute(
            """
            INSERT INTO step_dependencies
            (workflow_id, revision, step_id, depends_on)
            VALUES (?, 1, 'rail', 'alternative')
            """,
            (wid,),
        )

        with pytest.raises(WorkflowIntegrityError):
            discover_claims(db, wid, OWNER)
