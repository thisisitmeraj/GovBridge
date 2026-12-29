import sqlite3

import pytest
import test_dispatch as fixtures

from govbridge.persistence import consent, executor
from govbridge.persistence.acknowledgement import (
    acknowledge_handoff,
)
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = "owner1"

base_claimed = fixtures.claimed


@pytest.fixture(name="handoff")
def fixture_handoff(request):
    db, wid, attempt_id = request.getfixturevalue("base_claimed")

    executor.execute_claimed_operation(db, wid, OWNER, attempt_id)

    action_hash = db.execute(
        "SELECT action_hash FROM execution_attempts WHERE id = ?",
        (attempt_id,),
    ).fetchone()[0]

    return db, wid, attempt_id, action_hash


def acknowledge(handoff):
    db, wid, attempt_id, action_hash = handoff

    return acknowledge_handoff(db, wid, OWNER, attempt_id, action_hash)


def test_acknowledgement_success(handoff):
    result = acknowledge(handoff)

    assert result.acknowledgement == "HANDOFF_REVIEWED"
    assert result.external_completion_verified is False
    assert result.acknowledged_at == 1000


def test_acknowledgement_persisted(handoff):
    db, _, attempt_id, action_hash = handoff

    acknowledge(handoff)

    row = db.execute(
        "SELECT * FROM handoff_acknowledgements WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchone()

    assert row["actor_id"] == OWNER
    assert row["action_hash"] == action_hash
    assert row["external_completion_verified"] == 0


def test_wrong_owner(handoff):
    db, wid, attempt_id, action_hash = handoff

    with pytest.raises(WorkflowNotFound):
        acknowledge_handoff(db, wid, "other_owner", attempt_id, action_hash)


def test_wrong_action_hash(handoff):
    db, wid, attempt_id, _ = handoff

    with pytest.raises(AuthorizationRequired):
        acknowledge_handoff(db, wid, OWNER, attempt_id, "0" * 64)


def test_wrong_attempt(handoff):
    db, wid, _, action_hash = handoff

    with pytest.raises(WorkflowNotFound):
        acknowledge_handoff(db, wid, OWNER, "unknown", action_hash)


def test_wrong_revision(handoff):
    db, wid, attempt_id, action_hash = handoff

    with pytest.raises(AuthorizationRequired):
        acknowledge_handoff(db, wid, OWNER, attempt_id, action_hash, revision=2)


def test_duplicate_acknowledgement(handoff):
    acknowledge(handoff)

    with pytest.raises(AuthorizationRequired):
        acknowledge(handoff)


def test_acknowledgement_does_not_complete_step(handoff):
    db, wid, attempt_id, _ = handoff

    result = acknowledge(handoff)

    step = db.execute(
        "SELECT state FROM workflow_steps WHERE workflow_id = ? AND step_id = ?",
        (wid, result.step_id),
    ).fetchone()

    attempt = db.execute(
        "SELECT state FROM execution_attempts WHERE id = ?",
        (attempt_id,),
    ).fetchone()

    assert step["state"] == "AWAITING_USER"
    assert attempt["state"] == "AWAITING_USER"


def test_no_provider_invocation(handoff, monkeypatch):
    def forbidden(operation):
        pytest.fail("Acknowledgement invoked provider")

    monkeypatch.setattr(executor, "execute_operation", forbidden)

    acknowledge(handoff)


def test_invalid_timestamp(handoff, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 999)

    with pytest.raises(AuthorizationRequired):
        acknowledge(handoff)


@pytest.mark.parametrize(
    "state",
    ["FAILED", "CANCELLED", "COMPLETED"],
)
def test_inactive_workflow(handoff, state):
    db, wid, _, _ = handoff

    db.execute(
        "UPDATE workflows SET state = ? WHERE id = ?",
        (state, wid),
    )

    with pytest.raises(AuthorizationRequired):
        acknowledge(handoff)


def test_immutable_acknowledgement(handoff):
    db, _, attempt_id, _ = handoff

    acknowledge(handoff)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE handoff_acknowledgements "
            "SET acknowledged_at = 2000 "
            "WHERE attempt_id = ?",
            (attempt_id,),
        )


def test_acknowledgement_cannot_be_deleted(handoff):
    db, _, attempt_id, _ = handoff

    acknowledge(handoff)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "DELETE FROM handoff_acknowledgements WHERE attempt_id = ?",
            (attempt_id,),
        )


def test_acknowledgement_cannot_be_replaced(handoff):
    db, _, attempt_id, _ = handoff

    acknowledge(handoff)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT OR REPLACE INTO "
            "handoff_acknowledgements "
            "SELECT * FROM handoff_acknowledgements "
            "WHERE attempt_id = ?",
            (attempt_id,),
        )


def test_external_completion_cannot_be_forged(handoff):
    db, _, attempt_id, action_hash = handoff

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            INSERT INTO handoff_acknowledgements
            VALUES (?, ?, ?, 1000, 'HANDOFF_REVIEWED', 1)
            """,
            (attempt_id, OWNER, action_hash),
        )


def test_acknowledgement_before_dispatch(request):
    db, wid, attempt_id = request.getfixturevalue("base_claimed")

    action_hash = db.execute(
        "SELECT action_hash FROM execution_attempts WHERE id = ?",
        (attempt_id,),
    ).fetchone()[0]

    with pytest.raises(WorkflowNotFound):
        acknowledge_handoff(db, wid, OWNER, attempt_id, action_hash)
