import pytest

from govbridge.persistence import consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
    revoke_approval,
)
from govbridge.persistence.authorization import (
    check_authorization,
    evaluate_authorization,
)
from govbridge.persistence.database import connect_database
from govbridge.persistence.integrity import verify_graph
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowIntegrityError,
    WorkflowNotFound,
    create_workflow,
)
from govbridge.persistence.states import StepState
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
    transition_step,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints

STEP = "ksrtc_search_routes"


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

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

        plan = coordinate(intent).plan

        wid = create_workflow(db, "owner1", plan)

        transition_step(
            db,
            wid,
            "owner1",
            STEP,
            StepState.PENDING,
            StepState.AWAITING_APPROVAL,
        )

        preview = preview_action(db, wid, "owner1", STEP)

        aid = grant_approval(
            db,
            wid,
            "owner1",
            STEP,
            preview["action_hash"],
            60,
        )

        yield db, wid, aid


def evaluate(workflow):
    db, wid, aid = workflow

    return evaluate_authorization(db, wid, "owner1", STEP, aid)


def test_valid_graph(workflow):
    db, wid, _ = workflow

    plan = verify_graph(db, wid, "owner1")

    assert len(plan.steps) == 6


def test_valid_authorization(workflow):
    result = evaluate(workflow)

    assert result.eligible is True
    assert result.execution_enabled is False
    assert len(result.operation_key) == 64
    assert len(result.action_hash) == 64


def test_missing_approval(workflow):
    db, wid, _ = workflow

    with pytest.raises(AuthorizationRequired):
        evaluate_authorization(db, wid, "owner1", STEP, "missing")


def test_cross_owner(workflow):
    db, wid, aid = workflow

    with pytest.raises(WorkflowNotFound):
        evaluate_authorization(db, wid, "owner2", STEP, aid)


def test_expired_approval(workflow, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


def test_revoked_approval(workflow):
    db, wid, aid = workflow

    revoke_approval(db, aid, wid, "owner1")

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


def test_consumed_approval(workflow):
    db, _, aid = workflow

    db.execute(
        "UPDATE approvals SET consumed_at = 1000 WHERE id = ?",
        (aid,),
    )

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


@pytest.mark.parametrize(
    "state",
    [
        "PENDING",
        "RUNNING",
        "COMPLETED",
        "FAILED",
        "CANCELLED",
        "BLOCKED",
        "AWAITING_USER",
        "RECONCILIATION_REQUIRED",
    ],
)
def test_ineligible_step_state(workflow, state):
    db, wid, _ = workflow

    db.execute(
        "UPDATE workflow_steps SET state = ? WHERE workflow_id = ? AND step_id = ?",
        (state, wid, STEP),
    )

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


def test_cancelled_workflow(workflow):
    db, wid, _ = workflow

    db.execute(
        "UPDATE workflows SET state = 'CANCELLED' WHERE id = ?",
        (wid,),
    )

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


def test_wrong_revision(workflow):
    db, wid, aid = workflow

    with pytest.raises(AuthorizationRequired):
        evaluate_authorization(db, wid, "owner1", STEP, aid, revision=2)


def test_added_dependency_detected(workflow):
    db, wid, _ = workflow

    db.execute(
        "INSERT INTO step_dependencies VALUES (?, ?, ?, ?)",
        (wid, 1, STEP, "irctc_search_routes"),
    )

    with pytest.raises(WorkflowIntegrityError):
        evaluate(workflow)


def test_removed_dependency_detected(workflow):
    db, wid, _ = workflow

    db.execute("DROP TRIGGER immutable_dependency_delete")

    db.execute(
        "DELETE FROM step_dependencies WHERE workflow_id = ?",
        (wid,),
    )

    with pytest.raises(WorkflowIntegrityError):
        evaluate(workflow)


def test_changed_operation_detected(workflow):
    db, wid, _ = workflow

    db.execute("DROP TRIGGER immutable_step_contract")

    db.execute(
        "UPDATE workflow_steps "
        "SET operation_json = '{}' "
        "WHERE workflow_id = ? AND step_id = ?",
        (wid, STEP),
    )

    with pytest.raises(WorkflowIntegrityError):
        evaluate(workflow)


def test_added_step_detected(workflow):
    db, wid, _ = workflow

    db.execute(
        "INSERT INTO workflow_steps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            wid,
            1,
            "unexpected",
            "validation",
            "PENDING",
            None,
            0,
            "unexpected-key",
            "test",
            "test",
        ),
    )

    with pytest.raises(WorkflowIntegrityError):
        evaluate(workflow)


def test_transaction_required(workflow):
    db, wid, aid = workflow

    with pytest.raises(RuntimeError):
        check_authorization(db, wid, "owner1", STEP, aid)


def test_no_execution_side_effect(workflow):
    db, wid, aid = workflow

    evaluate(workflow)

    step = db.execute(
        "SELECT state FROM workflow_steps WHERE workflow_id = ? AND step_id = ?",
        (wid, STEP),
    ).fetchone()

    approval = db.execute(
        "SELECT consumed_at FROM approvals WHERE id = ?",
        (aid,),
    ).fetchone()

    assert step["state"] == "AWAITING_APPROVAL"
    assert approval["consumed_at"] is None


def test_connected_dependency_required(workflow):
    db, wid, _ = workflow

    original = verify_graph(db, wid, "owner1")

    steps = tuple(
        step.model_copy(update={"dependencies": ("irctc_search_routes",)})
        if step.id == STEP
        else step
        for step in original.steps
    )

    connected = original.model_copy(update={"steps": steps})

    new_id = create_workflow(db, "owner1", connected)

    transition_step(
        db,
        new_id,
        "owner1",
        STEP,
        StepState.PENDING,
        StepState.AWAITING_APPROVAL,
    )

    preview = preview_action(db, new_id, "owner1", STEP)

    aid = grant_approval(
        db,
        new_id,
        "owner1",
        STEP,
        preview["action_hash"],
        60,
    )

    with pytest.raises(DependencyIncomplete):
        evaluate_authorization(db, new_id, "owner1", STEP, aid)
