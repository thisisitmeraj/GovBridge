import sqlite3

import pytest

from govbridge.persistence import consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
    revoke_approval,
)
from govbridge.persistence.claims import (
    DuplicateClaim,
    claim_operation,
)
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowNotFound,
    create_workflow,
)
from govbridge.persistence.states import (
    StepState,
    WorkflowState,
)
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    transition_step,
    transition_workflow,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import (
    CitizenIntent,
    TravelConstraints,
)

OWNER = "owner1"
STEP = "ksrtc_search_routes"


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

    intent = CitizenIntent(
        goal="Travel from Bengaluru to Ooty",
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

        wid = create_workflow(db, OWNER, coordinate(intent).plan)

        transition_workflow(
            db,
            wid,
            OWNER,
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
        )

        aid = prepare_approval(db, wid, STEP)

        yield db, wid, aid


def prepare_approval(db, wid, step):
    transition_step(
        db,
        wid,
        OWNER,
        step,
        StepState.PENDING,
        StepState.AWAITING_APPROVAL,
    )

    preview = preview_action(db, wid, OWNER, step)

    return grant_approval(
        db,
        wid,
        OWNER,
        step,
        preview["action_hash"],
        60,
    )


def claim(workflow):
    db, wid, aid = workflow

    return claim_operation(db, wid, OWNER, STEP, aid)


def assert_unclaimed(workflow):
    db, wid, aid = workflow

    assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 0

    assert (
        db.execute(
            "SELECT consumed_at FROM approvals WHERE id = ?",
            (aid,),
        ).fetchone()[0]
        is None
    )

    assert (
        db.execute(
            "SELECT state FROM workflows WHERE id = ?",
            (wid,),
        ).fetchone()[0]
        == "AWAITING_APPROVAL"
    )

    assert (
        db.execute(
            "SELECT state FROM workflow_steps WHERE workflow_id = ? AND step_id = ?",
            (wid, STEP),
        ).fetchone()[0]
        == "AWAITING_APPROVAL"
    )


def test_successful_claim(workflow):
    db, wid, aid = workflow

    result = claim(workflow)

    assert result.state == "CLAIMED"
    assert result.dispatched is False
    assert result.approval_id == aid
    assert result.claimed_at == 1000

    attempt = db.execute("SELECT * FROM execution_attempts").fetchone()

    assert attempt["id"] == result.attempt_id
    assert attempt["operation_key"] == result.operation_key

    assert (
        db.execute(
            "SELECT consumed_at FROM approvals WHERE id = ?",
            (aid,),
        ).fetchone()[0]
        == 1000
    )

    assert (
        db.execute(
            "SELECT state FROM workflows WHERE id = ?",
            (wid,),
        ).fetchone()[0]
        == "EXECUTING"
    )

    assert (
        db.execute(
            "SELECT state FROM workflow_steps WHERE workflow_id = ? AND step_id = ?",
            (wid, STEP),
        ).fetchone()[0]
        == "RUNNING"
    )


def test_duplicate_claim_rejected(workflow):
    claim(workflow)

    with pytest.raises(DuplicateClaim):
        claim(workflow)


def test_wrong_owner_rejected(workflow):
    db, wid, aid = workflow

    with pytest.raises(WorkflowNotFound):
        claim_operation(db, wid, "owner2", STEP, aid)

    assert_unclaimed(workflow)


def test_missing_approval_rejected(workflow):
    db, wid, _aid = workflow

    with pytest.raises(AuthorizationRequired):
        claim_operation(db, wid, OWNER, STEP, "missing")

    assert_unclaimed(workflow)


def test_expired_approval_rejected(workflow, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

    with pytest.raises(AuthorizationRequired):
        claim(workflow)

    assert_unclaimed(workflow)


def test_revoked_approval_rejected(workflow):
    db, wid, aid = workflow

    revoke_approval(db, aid, wid, OWNER)

    with pytest.raises(AuthorizationRequired):
        claim(workflow)

    assert_unclaimed(workflow)


def test_approval_cannot_authorize_other_step(
    workflow,
):
    db, wid, aid = workflow

    prepare_approval(db, wid, "irctc_search_routes")

    with pytest.raises(AuthorizationRequired):
        claim_operation(
            db,
            wid,
            OWNER,
            "irctc_search_routes",
            aid,
        )

    assert_unclaimed(workflow)


def test_multiple_independent_claims(workflow):
    db, wid, _aid = workflow

    second_step = "irctc_search_routes"

    second_approval = prepare_approval(db, wid, second_step)

    first = claim(workflow)

    second = claim_operation(
        db,
        wid,
        OWNER,
        second_step,
        second_approval,
    )

    assert first.attempt_id != second.attempt_id
    assert first.operation_key != second.operation_key

    assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 2


def test_insert_failure_rolls_back_everything(
    workflow,
):
    db, _wid, _aid = workflow

    db.execute(
        """
        CREATE TRIGGER synthetic_claim_failure
        BEFORE INSERT ON execution_attempts
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        claim(workflow)

    assert_unclaimed(workflow)

    db.execute("DROP TRIGGER synthetic_claim_failure")

    assert claim(workflow).state == "CLAIMED"


def test_claim_result_immutable(workflow):
    from pydantic import ValidationError

    result = claim(workflow)

    with pytest.raises(ValidationError):
        result.dispatched = True
