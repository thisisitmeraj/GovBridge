import sqlite3

import pytest
import test_claim_crashes as crash_fixtures
import test_claims as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.claims import DuplicateClaim
from govbridge.persistence.database import (
    connect_database,
    transaction,
)

OWNER = fixtures.OWNER
STEP = fixtures.STEP

workflow = fixtures.workflow
crash_workflow = crash_fixtures.workflow


def events(db, wid):
    return list_audit_events(db, wid, OWNER, limit=100)


def claim_events(db, wid):
    return [
        event for event in events(db, wid) if event["event_type"] == "OPERATION_CLAIMED"
    ]


def test_claim_event_contract(workflow):
    db, wid, _ = workflow
    before = events(db, wid)

    result = fixtures.claim(workflow)

    after = events(db, wid)

    assert after[:-1] == before

    event = after[-1]

    assert event["event_type"] == "OPERATION_CLAIMED"
    assert event["workflow_id"] == wid
    assert event["revision"] == 1
    assert event["step_id"] == STEP
    assert event["attempt_id"] == result.attempt_id
    assert event["actor_id"] == "govbridge"
    assert event["actor_kind"] == "SYSTEM"
    assert event["previous_state"] is None
    assert event["next_state"] == "CLAIMED"
    assert event["mode"] == "ASSISTED"
    assert event["outcome"] == "RECORDED"
    assert event["reason_code"] == "CLAIM_ACCEPTED"
    assert event["occurred_at"] == result.claimed_at
    assert event["approval_id"] is None
    assert event["consent_id"] is None


def test_audit_failure_rolls_back_claim(workflow):
    db, wid, _ = workflow
    before = events(db, wid)

    db.execute(
        """
        CREATE TEMP TRIGGER reject_claim_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type = 'OPERATION_CLAIMED'
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        fixtures.claim(workflow)

    fixtures.assert_unclaimed(workflow)

    assert events(db, wid) == before
    assert not db.in_transaction

    db.execute("DROP TRIGGER reject_claim_audit")

    fixtures.claim(workflow)

    assert len(claim_events(db, wid)) == 1


def test_duplicate_claim_only_records_denial(workflow):
    db, wid, _ = workflow

    fixtures.claim(workflow)

    before = events(db, wid)

    with pytest.raises(DuplicateClaim):
        fixtures.claim(workflow)

    after = events(db, wid)

    assert after[:-1] == before
    assert after[-1]["event_type"] == "AUTHORIZATION_DENIED"
    assert len(claim_events(db, wid)) == 1


def test_duplicate_claim_event_rejected(workflow):
    db, wid, _ = workflow

    result = fixtures.claim(workflow)

    before = events(db, wid)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "OPERATION_CLAIMED",
            step_id=STEP,
            attempt_id=result.attempt_id,
            next_state="CLAIMED",
            mode="ASSISTED",
        )

    assert events(db, wid) == before


def test_unknown_attempt_event_rejected(workflow):
    db, wid, _ = workflow

    before = events(db, wid)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "OPERATION_CLAIMED",
            step_id=STEP,
            attempt_id="a" * 32,
            next_state="CLAIMED",
            mode="ASSISTED",
        )

    assert events(db, wid) == before


@pytest.mark.parametrize(
    "boundary",
    [
        "before_consumption",
        "after_consumption",
        "after_insert",
    ],
)
def test_uncommitted_crash_has_no_claim_event(crash_workflow, boundary):
    crash_fixtures.crash_process(crash_workflow, boundary)

    path, wid, _ = crash_workflow

    with connect_database(path) as db:
        crash_fixtures.assert_integrity(db)

        assert claim_events(db, wid) == []

        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 0


def test_committed_claim_event_survives_crash(
    crash_workflow,
):
    crash_fixtures.crash_process(crash_workflow, "after_commit")

    path, wid, _ = crash_workflow

    with connect_database(path) as db:
        crash_fixtures.assert_integrity(db)

        recorded = claim_events(db, wid)

        assert len(recorded) == 1

        attempt = db.execute("SELECT * FROM execution_attempts").fetchone()

        assert recorded[0]["attempt_id"] == attempt["id"]
        assert recorded[0]["occurred_at"] == attempt["claimed_at"]
        assert attempt["state"] == "CLAIMED"
