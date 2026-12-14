import pytest

from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowNotFound,
    create_workflow,
    get_workflow,
    list_steps,
)
from govbridge.persistence.states import (
    InvalidTransition,
    StepState,
    WorkflowState,
)
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
    StaleState,
    transition_step,
    transition_workflow,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints

W = WorkflowState
S = StepState


@pytest.fixture
def workflow(tmp_path):
    intent = CitizenIntent(
        goal="Compare Bengaluru to Ooty travel",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-15",
            travel="both",
        ),
    )

    with connect_database(tmp_path / "test.db") as db:
        migrate(db)

        workflow_id = create_workflow(db, "owner1", coordinate(intent).plan)

        yield db, workflow_id


def test_workflow_transition(workflow):
    db, wid = workflow

    transition_workflow(db, wid, "owner1", W.VALIDATED, W.AWAITING_APPROVAL)

    assert get_workflow(db, wid, "owner1")["state"] == W.AWAITING_APPROVAL


def test_stale_workflow_state(workflow):
    db, wid = workflow

    with pytest.raises(StaleState):
        transition_workflow(db, wid, "owner1", W.PLANNED, W.VALIDATED)


def test_invalid_workflow_transition(workflow):
    db, wid = workflow

    with pytest.raises(InvalidTransition):
        transition_workflow(db, wid, "owner1", W.VALIDATED, W.COMPLETED)


def test_cross_owner_workflow_denied(workflow):
    db, wid = workflow

    with pytest.raises(WorkflowNotFound):
        transition_workflow(db, wid, "owner2", W.VALIDATED, W.CANCELLED)


def test_execution_without_authorization_denied(workflow):
    db, wid = workflow

    transition_workflow(db, wid, "owner1", W.VALIDATED, W.AWAITING_APPROVAL)

    with pytest.raises(AuthorizationRequired):
        transition_workflow(db, wid, "owner1", W.AWAITING_APPROVAL, W.EXECUTING)


def test_provider_awaiting_approval(workflow):
    db, wid = workflow

    transition_step(
        db,
        wid,
        "owner1",
        "ksrtc_search_routes",
        S.PENDING,
        S.AWAITING_APPROVAL,
    )

    steps = {row["step_id"]: row["state"] for row in list_steps(db, wid, "owner1")}

    assert steps["ksrtc_search_routes"] == S.AWAITING_APPROVAL


def test_provider_ready_without_approval_denied(workflow):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired):
        transition_step(
            db,
            wid,
            "owner1",
            "ksrtc_search_routes",
            S.PENDING,
            S.READY,
        )


def test_dependencies_incomplete(workflow):
    db, wid = workflow

    with pytest.raises(DependencyIncomplete):
        transition_step(db, wid, "owner1", "validate", S.PENDING, S.READY)


def test_cross_owner_step_denied(workflow):
    db, wid = workflow

    with pytest.raises(WorkflowNotFound):
        transition_step(db, wid, "owner2", "validate", S.PENDING, S.BLOCKED)


def test_stale_step_state(workflow):
    db, wid = workflow

    with pytest.raises(StaleState):
        transition_step(db, wid, "owner1", "validate", S.READY, S.RUNNING)


def test_missing_step(workflow):
    db, wid = workflow

    with pytest.raises(WorkflowNotFound):
        transition_step(db, wid, "owner1", "missing", S.PENDING, S.BLOCKED)


def test_cancelled_workflow_blocks_steps(workflow):
    db, wid = workflow

    transition_workflow(db, wid, "owner1", W.VALIDATED, W.CANCELLED)

    with pytest.raises(InvalidTransition):
        transition_step(db, wid, "owner1", "validate", S.PENDING, S.BLOCKED)


def test_failed_transition_preserves_state(workflow):
    db, wid = workflow

    with pytest.raises(DependencyIncomplete):
        transition_step(db, wid, "owner1", "validate", S.PENDING, S.READY)

    steps = {row["step_id"]: row["state"] for row in list_steps(db, wid, "owner1")}

    assert steps["validate"] == S.PENDING


def test_terminal_workflow_protected(workflow):
    db, wid = workflow

    transition_workflow(db, wid, "owner1", W.VALIDATED, W.CANCELLED)

    with pytest.raises(InvalidTransition):
        transition_workflow(db, wid, "owner1", W.CANCELLED, W.VALIDATED)


def test_replanning_disabled(workflow):
    db, wid = workflow

    with pytest.raises(InvalidTransition):
        transition_workflow(db, wid, "owner1", W.VALIDATED, W.REPLANNING)
