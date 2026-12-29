import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import test_citizen_review as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.citizen_review import (
    confirm_review,
    preview_review,
)
from govbridge.persistence.database import (
    connect_database,
    transaction,
)
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = fixtures.OWNER

base_workflow = fixtures.base_workflow
fixture_reviewable = fixtures.fixture_reviewable


def events(db, wid):
    return list_audit_events(db, wid, OWNER, limit=100)


def test_review_event_contract(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        before = events(db, wid)

        result = fixtures.confirm(db, wid)

        after = events(db, wid)
        assert after[:-1] == before

        event = after[-1]

        assert event["event_type"] == "REVIEW_CONFIRMED"
        assert event["workflow_id"] == wid
        assert event["revision"] == 1
        assert event["step_id"] == "review"
        assert event["actor_kind"] == "CITIZEN"
        assert event["actor_id"] == OWNER
        assert event["previous_state"] == "RUNNING"
        assert event["next_state"] == "COMPLETED"
        assert event["outcome"] == "LOCAL_COMPLETED"
        assert event["reason_code"] == "LOCAL_REVIEW_CONFIRMED"
        assert event["attempt_id"] is None
        assert event["approval_id"] is None
        assert event["consent_id"] is None
        assert event["mode"] is None
        assert event["occurred_at"] == 1000
        assert result["external_completion_verified"] is False


def test_review_event_order(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        fixtures.confirm(db, wid)

        recorded = events(db, wid)

        validation = [
            e["sequence"] for e in recorded if e["event_type"] == "VALIDATION_COMPLETED"
        ]

        review = [
            e["sequence"] for e in recorded if e["event_type"] == "REVIEW_CONFIRMED"
        ]

        assert len(validation) == 1
        assert len(review) == 1
        assert validation[0] < review[0]


def test_preview_does_not_record_confirmation(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        before = events(db, wid)

        preview_review(db, wid, OWNER)
        preview_review(db, wid, OWNER)

        assert events(db, wid) == before


def test_audit_failure_rolls_back_review(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        before = events(db, wid)

        db.execute(
            """
            CREATE TEMP TRIGGER reject_review_audit
            BEFORE INSERT ON audit_events
            WHEN NEW.event_type = 'REVIEW_CONFIRMED'
            BEGIN
                SELECT RAISE(ABORT, 'Synthetic audit failure');
            END
            """
        )

        with pytest.raises(sqlite3.IntegrityError):
            fixtures.confirm(db, wid)

        assert fixtures.review_state(db, wid) == "PENDING"
        assert fixtures.review_count(db, wid) == 0
        assert events(db, wid) == before
        assert not db.in_transaction

        db.execute("DROP TRIGGER reject_review_audit")

        fixtures.confirm(db, wid)

        assert fixtures.review_count(db, wid) == 1
        assert events(db, wid)[-1]["event_type"] == ("REVIEW_CONFIRMED")


def test_wrong_hash_no_event(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        before = events(db, wid)

        with pytest.raises(AuthorizationRequired):
            confirm_review(db, wid, OWNER, "0" * 64)

        assert events(db, wid) == before


def test_wrong_owner_no_event(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        preview = preview_review(db, wid, OWNER)
        before = events(db, wid)

        with pytest.raises(WorkflowNotFound):
            confirm_review(db, wid, "other_owner", preview["review_hash"])

        assert events(db, wid) == before


def test_replay_no_extra_event(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        preview = preview_review(db, wid, OWNER)

        confirm_review(db, wid, OWNER, preview["review_hash"])

        before = events(db, wid)

        with pytest.raises(AuthorizationRequired):
            confirm_review(db, wid, OWNER, preview["review_hash"])

        assert events(db, wid) == before


def record_review_event(db, wid):
    with transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "REVIEW_CONFIRMED",
            step_id="review",
            previous_state="RUNNING",
            next_state="COMPLETED",
        )


def test_fabricated_review_event_rejected(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        before = events(db, wid)

        with pytest.raises(sqlite3.IntegrityError):
            record_review_event(db, wid)

        assert events(db, wid) == before


def test_duplicate_review_event_rejected(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        fixtures.confirm(db, wid)

        before = events(db, wid)

        with pytest.raises(sqlite3.IntegrityError):
            record_review_event(db, wid)

        assert events(db, wid) == before


def test_completed_state_without_review_rejected(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        db.execute(
            "UPDATE workflow_steps SET state = 'COMPLETED' "
            "WHERE workflow_id = ? AND step_id = 'review'",
            (wid,),
        )

        before = events(db, wid)

        with pytest.raises(sqlite3.IntegrityError):
            record_review_event(db, wid)

        assert events(db, wid) == before


@pytest.mark.parametrize("workers", [2, 3])
def test_concurrent_review_single_audit_event(reviewable, workers):
    path, wid = reviewable

    with connect_database(path) as db:
        preview = preview_review(db, wid, OWNER)

    barrier = Barrier(workers)

    def worker(_):
        with connect_database(path) as db:
            barrier.wait(timeout=15)

            try:
                confirm_review(db, wid, OWNER, preview["review_hash"])
                return "COMPLETED"

            except AuthorizationRequired:
                return "DENIED"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(worker, range(workers)))

    assert results.count("COMPLETED") == 1
    assert results.count("DENIED") == workers - 1

    with connect_database(path) as db:
        recorded = [e for e in events(db, wid) if e["event_type"] == "REVIEW_CONFIRMED"]

        assert len(recorded) == 1
        assert fixtures.review_count(db, wid) == 1
        assert fixtures.review_state(db, wid) == "COMPLETED"
