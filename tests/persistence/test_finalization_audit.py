import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import test_workflow_progress as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.database import (
    connect_database,
    transaction,
)
from govbridge.persistence.finalization import finalize_workflow
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)

OWNER = fixtures.OWNER

base_workflow = fixtures.base_workflow
reviewable = fixtures.reviewable


def events(db, wid):
    return list_audit_events(db, wid, OWNER, limit=100)


def confirm(db, wid):
    return fixtures.review_tests.confirm(db, wid)


def finalize(db, wid):
    return finalize_workflow(db, wid, OWNER)


def test_finalization_event_contract(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        before = events(db, wid)

        result = finalize(db, wid)

        after = events(db, wid)
        assert after[:-1] == before

        event = after[-1]

        assert event["event_type"] == "WORKFLOW_FINALIZED"
        assert event["workflow_id"] == wid
        assert event["revision"] == 1
        assert event["actor_kind"] == "SYSTEM"
        assert event["actor_id"] == "govbridge"
        assert event["previous_state"] == "EXECUTING"
        assert event["next_state"] == "COMPLETED"
        assert event["outcome"] == "LOCAL_COMPLETED"
        assert event["reason_code"] == "LOCAL_WORKFLOW_COMPLETED"
        assert event["step_id"] is None
        assert event["attempt_id"] is None
        assert event["approval_id"] is None
        assert event["consent_id"] is None
        assert event["mode"] is None
        assert event["occurred_at"] == 1000
        assert result["external_completion_verified"] is False


def test_complete_lifecycle_event_order(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        finalize(db, wid)

        recorded = events(db, wid)

        def sequences(event_type):
            return [e["sequence"] for e in recorded if e["event_type"] == event_type]

        acknowledgements = sequences("HANDOFF_ACKNOWLEDGED")
        validation = sequences("VALIDATION_COMPLETED")
        review = sequences("REVIEW_CONFIRMED")
        finalization = sequences("WORKFLOW_FINALIZED")

        assert len(acknowledgements) == 4
        assert len(validation) == 1
        assert len(review) == 1
        assert len(finalization) == 1

        assert max(acknowledgements) < validation[0] < review[0] < finalization[0]


def test_audit_failure_rolls_back_finalization(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        before = events(db, wid)

        db.execute(
            """
            CREATE TEMP TRIGGER reject_finalization_audit
            BEFORE INSERT ON audit_events
            WHEN NEW.event_type = 'WORKFLOW_FINALIZED'
            BEGIN
                SELECT RAISE(ABORT, 'Synthetic audit failure');
            END
            """
        )

        with pytest.raises(sqlite3.IntegrityError):
            finalize(db, wid)

        assert fixtures.workflow_state(db, wid) == "EXECUTING"
        assert events(db, wid) == before
        assert not db.in_transaction

        db.execute("DROP TRIGGER reject_finalization_audit")

        finalize(db, wid)

        assert fixtures.workflow_state(db, wid) == "COMPLETED"
        assert events(db, wid)[-1]["event_type"] == ("WORKFLOW_FINALIZED")


def test_premature_finalization_no_event(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        before = events(db, wid)

        with pytest.raises(DependencyIncomplete):
            finalize(db, wid)

        assert events(db, wid) == before


def test_wrong_owner_no_event(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        before = events(db, wid)

        with pytest.raises(WorkflowNotFound):
            finalize_workflow(db, wid, "other_owner")

        assert events(db, wid) == before


def test_wrong_revision_no_event(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        before = events(db, wid)

        with pytest.raises(AuthorizationRequired):
            finalize_workflow(db, wid, OWNER, revision=2)

        assert events(db, wid) == before


def test_finalization_replay_no_event(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        finalize(db, wid)

        before = events(db, wid)

        with pytest.raises(AuthorizationRequired):
            finalize(db, wid)

        assert events(db, wid) == before


def record_finalization_event(db, wid):
    with transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "WORKFLOW_FINALIZED",
            previous_state="EXECUTING",
            next_state="COMPLETED",
        )


def test_fabricated_finalization_event_rejected(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        before = events(db, wid)

        with pytest.raises(sqlite3.IntegrityError):
            record_finalization_event(db, wid)

        assert events(db, wid) == before


def test_duplicate_finalization_event_rejected(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        finalize(db, wid)

        before = events(db, wid)

        with pytest.raises(sqlite3.IntegrityError):
            record_finalization_event(db, wid)

        assert events(db, wid) == before


def test_completed_without_review_rejected(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        db.execute(
            "UPDATE workflows SET state = 'COMPLETED' WHERE id = ?",
            (wid,),
        )

        before = events(db, wid)

        with pytest.raises(sqlite3.IntegrityError):
            record_finalization_event(db, wid)

        assert events(db, wid) == before


def test_finalization_audit_persistence(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)
        finalize(db, wid)

        before = events(db, wid)

    with connect_database(path) as db:
        assert events(db, wid) == before
        assert fixtures.workflow_state(db, wid) == "COMPLETED"


@pytest.mark.parametrize("workers", [2, 3])
def test_concurrent_finalization_single_event(reviewable, workers):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)

    barrier = Barrier(workers)

    def worker(_):
        with connect_database(path) as db:
            barrier.wait(timeout=15)

            try:
                finalize(db, wid)
                return "COMPLETED"

            except AuthorizationRequired:
                return "DENIED"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(worker, range(workers)))

    assert results.count("COMPLETED") == 1
    assert results.count("DENIED") == workers - 1

    with connect_database(path) as db:
        recorded = [
            e for e in events(db, wid) if e["event_type"] == "WORKFLOW_FINALIZED"
        ]

        assert len(recorded) == 1
        assert fixtures.workflow_state(db, wid) == "COMPLETED"
