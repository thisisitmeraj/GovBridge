import sqlite3

import pytest
import test_internal_validation as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.database import transaction
from govbridge.persistence.internal_validation import execute_validation
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)

OWNER = fixtures.OWNER

base_workflow = fixtures.base_workflow
fixture_prepared = fixtures.fixture_prepared


def events(prepared):
    db, wid = prepared
    return list_audit_events(db, wid, OWNER, limit=100)


def test_validation_event_contract(prepared):
    _, wid = prepared

    fixtures.prepare_handoffs(prepared)
    before = events(prepared)

    result = fixtures.validate(prepared)

    after = events(prepared)
    assert after[:-1] == before

    event = after[-1]

    assert event["event_type"] == "VALIDATION_COMPLETED"
    assert event["workflow_id"] == wid
    assert event["revision"] == 1
    assert event["step_id"] == "validate"
    assert event["actor_kind"] == "SYSTEM"
    assert event["actor_id"] == "govbridge"
    assert event["previous_state"] == "RUNNING"
    assert event["next_state"] == "COMPLETED"
    assert event["outcome"] == "LOCAL_COMPLETED"
    assert event["reason_code"] == "LOCAL_HANDOFFS_VALIDATED"
    assert event["attempt_id"] is None
    assert event["approval_id"] is None
    assert event["consent_id"] is None
    assert event["mode"] is None
    assert event["occurred_at"] == 1000
    assert result.external_completion_verified is False


def test_validation_event_order(prepared):
    fixtures.prepare_handoffs(prepared)
    fixtures.validate(prepared)

    recorded = events(prepared)

    acknowledgements = [
        event["sequence"]
        for event in recorded
        if event["event_type"] == "HANDOFF_ACKNOWLEDGED"
    ]

    validation = [
        event["sequence"]
        for event in recorded
        if event["event_type"] == "VALIDATION_COMPLETED"
    ]

    assert len(acknowledgements) == 4
    assert len(validation) == 1
    assert max(acknowledgements) < validation[0]


def test_audit_failure_rolls_back_validation(prepared):
    db, wid = prepared

    fixtures.prepare_handoffs(prepared)
    before = events(prepared)

    db.execute(
        """
        CREATE TEMP TRIGGER reject_validation_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type = 'VALIDATION_COMPLETED'
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        fixtures.validate(prepared)

    assert fixtures.validation_state(prepared) == "PENDING"

    count = db.execute(
        "SELECT COUNT(*) FROM validation_results WHERE workflow_id = ?",
        (wid,),
    ).fetchone()[0]

    assert count == 0
    assert events(prepared) == before
    assert not db.in_transaction

    db.execute("DROP TRIGGER reject_validation_audit")

    fixtures.validate(prepared)

    assert fixtures.validation_state(prepared) == "COMPLETED"
    assert events(prepared)[-1]["event_type"] == ("VALIDATION_COMPLETED")


def test_duplicate_validation_no_extra_event(prepared):
    fixtures.prepare_handoffs(prepared)
    fixtures.validate(prepared)

    before = events(prepared)

    with pytest.raises(AuthorizationRequired):
        fixtures.validate(prepared)

    assert events(prepared) == before


def test_wrong_owner_no_event(prepared):
    db, wid = prepared

    fixtures.prepare_handoffs(prepared)
    before = events(prepared)

    with pytest.raises(WorkflowNotFound):
        execute_validation(db, wid, "other_owner", "validate")

    assert events(prepared) == before


def test_wrong_revision_no_event(prepared):
    db, wid = prepared

    fixtures.prepare_handoffs(prepared)
    before = events(prepared)

    with pytest.raises(AuthorizationRequired):
        execute_validation(db, wid, OWNER, "validate", revision=2)

    assert events(prepared) == before


def test_unacknowledged_handoffs_no_event(prepared):
    fixtures.prepare_handoffs(prepared, acknowledge=False)

    before = events(prepared)

    with pytest.raises(DependencyIncomplete):
        fixtures.validate(prepared)

    assert events(prepared) == before


def record_validation_event(prepared):
    db, wid = prepared

    with transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "VALIDATION_COMPLETED",
            step_id="validate",
            previous_state="RUNNING",
            next_state="COMPLETED",
        )


def test_fabricated_validation_event_rejected(prepared):
    fixtures.prepare_handoffs(prepared)
    before = events(prepared)

    with pytest.raises(sqlite3.IntegrityError):
        record_validation_event(prepared)

    assert events(prepared) == before


def test_duplicate_validation_event_rejected(prepared):
    fixtures.prepare_handoffs(prepared)
    fixtures.validate(prepared)

    before = events(prepared)

    with pytest.raises(sqlite3.IntegrityError):
        record_validation_event(prepared)

    assert events(prepared) == before


def test_completed_state_without_evidence_rejected(prepared):
    db, wid = prepared

    fixtures.prepare_handoffs(prepared)

    db.execute(
        "UPDATE workflow_steps SET state = 'COMPLETED' "
        "WHERE workflow_id = ? AND step_id = 'validate'",
        (wid,),
    )

    before = events(prepared)

    with pytest.raises(sqlite3.IntegrityError):
        record_validation_event(prepared)

    assert events(prepared) == before
