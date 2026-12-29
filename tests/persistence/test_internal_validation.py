import json
import sqlite3

import pytest
import test_concurrent_claims as fixtures

from govbridge.persistence import executor
from govbridge.persistence.acknowledgement import acknowledge_handoff
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.internal_validation import execute_validation
from govbridge.persistence.repository import WorkflowNotFound, sha256
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)

OWNER = "owner1"

base_workflow = fixtures.workflow


@pytest.fixture(name="prepared")
def fixture_prepared(request):
    path, wid = request.getfixturevalue("base_workflow")

    with connect_database(path) as db:
        yield db, wid


def prepare_handoffs(prepared, acknowledge=True):
    db, wid = prepared

    steps = db.execute(
        "SELECT step_id FROM workflow_steps "
        "WHERE workflow_id = ? AND kind = 'provider'",
        (wid,),
    ).fetchall()

    for row in steps:
        step = row["step_id"]

        fixtures.prepare_step(db, wid, step)

        approval = fixtures.approve(db, wid, step)

        claim = claim_operation(db, wid, OWNER, step, approval)

        executor.execute_claimed_operation(db, wid, OWNER, claim.attempt_id)

        if acknowledge:
            acknowledge_handoff(db, wid, OWNER, claim.attempt_id, claim.action_hash)


def validate(prepared):
    db, wid = prepared

    return execute_validation(db, wid, OWNER, "validate")


def validation_state(prepared):
    db, wid = prepared

    return db.execute(
        "SELECT state FROM workflow_steps "
        "WHERE workflow_id = ? "
        "AND step_id = 'validate'",
        (wid,),
    ).fetchone()[0]


def test_validation_success(prepared):
    prepare_handoffs(prepared)

    result = validate(prepared)

    assert result.evidence_count == 4
    assert result.outcome == "LOCAL_HANDOFFS_VALIDATED"
    assert result.external_completion_verified is False
    assert validation_state(prepared) == "COMPLETED"


def test_validation_evidence_persisted(prepared):
    db, wid = prepared

    prepare_handoffs(prepared)

    result = validate(prepared)

    row = db.execute(
        "SELECT * FROM validation_results WHERE workflow_id = ?",
        (wid,),
    ).fetchone()

    assert row["actor_id"] == OWNER
    assert row["evidence_hash"] == result.evidence_hash
    assert sha256(row["evidence_json"]) == result.evidence_hash

    evidence = json.loads(row["evidence_json"])

    assert len(evidence) == 4
    assert all(item["external_completion_verified"] is False for item in evidence)


def test_missing_dependencies(prepared):
    with pytest.raises(AuthorizationRequired):
        validate(prepared)

    assert validation_state(prepared) == "PENDING"


def test_unacknowledged_handoffs(prepared):
    prepare_handoffs(prepared, acknowledge=False)

    with pytest.raises(DependencyIncomplete):
        validate(prepared)

    assert validation_state(prepared) == "PENDING"


def test_partial_acknowledgement(prepared):
    db, wid = prepared

    prepare_handoffs(prepared, acknowledge=False)

    row = db.execute(
        "SELECT id, action_hash FROM execution_attempts WHERE workflow_id = ? LIMIT 1",
        (wid,),
    ).fetchone()

    acknowledge_handoff(db, wid, OWNER, row["id"], row["action_hash"])

    with pytest.raises(DependencyIncomplete):
        validate(prepared)


def test_wrong_owner(prepared):
    db, wid = prepared

    prepare_handoffs(prepared)

    with pytest.raises(WorkflowNotFound):
        execute_validation(db, wid, "other_owner", "validate")


def test_wrong_revision(prepared):
    db, wid = prepared

    prepare_handoffs(prepared)

    with pytest.raises(AuthorizationRequired):
        execute_validation(db, wid, OWNER, "validate", revision=2)


def test_unknown_step(prepared):
    db, wid = prepared

    prepare_handoffs(prepared)

    with pytest.raises(WorkflowNotFound):
        execute_validation(db, wid, OWNER, "unknown")


@pytest.mark.parametrize(
    "step",
    ["ksrtc_search_routes", "review"],
)
def test_wrong_step_kind(prepared, step):
    db, wid = prepared

    prepare_handoffs(prepared)

    with pytest.raises(AuthorizationRequired):
        execute_validation(db, wid, OWNER, step)


def test_duplicate_validation(prepared):
    prepare_handoffs(prepared)

    validate(prepared)

    with pytest.raises(AuthorizationRequired):
        validate(prepared)


def test_provider_states_unchanged(prepared):
    db, wid = prepared

    prepare_handoffs(prepared)

    validate(prepared)

    rows = db.execute(
        "SELECT state FROM workflow_steps WHERE workflow_id = ? AND kind = 'provider'",
        (wid,),
    ).fetchall()

    assert len(rows) == 4
    assert all(row["state"] == "AWAITING_USER" for row in rows)


def test_review_not_automatically_completed(prepared):
    db, wid = prepared

    prepare_handoffs(prepared)

    validate(prepared)

    state = db.execute(
        "SELECT state FROM workflow_steps WHERE workflow_id = ? AND step_id = 'review'",
        (wid,),
    ).fetchone()[0]

    assert state == "PENDING"


def test_no_provider_invocation(prepared, monkeypatch):
    prepare_handoffs(prepared)

    def forbidden(operation):
        pytest.fail("Validation invoked provider")

    monkeypatch.setattr(executor, "execute_operation", forbidden)

    validate(prepared)


def test_validation_rollback(prepared):
    db, wid = prepared

    prepare_handoffs(prepared)

    db.execute(
        """
        CREATE TEMP TRIGGER reject_validation
        BEFORE INSERT ON validation_results
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        validate(prepared)

    assert validation_state(prepared) == "PENDING"

    count = db.execute(
        "SELECT COUNT(*) FROM validation_results WHERE workflow_id = ?",
        (wid,),
    ).fetchone()[0]

    assert count == 0


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE validation_results SET validated_at = 2000",
        "DELETE FROM validation_results",
        "INSERT OR REPLACE INTO validation_results SELECT * FROM validation_results",
    ],
)
def test_immutable_validation_evidence(prepared, statement):
    db, _ = prepared

    prepare_handoffs(prepared)

    validate(prepared)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(statement)
