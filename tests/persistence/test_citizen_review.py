import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import test_concurrent_claims as fixtures
import test_internal_validation as validation

from govbridge.capabilities import Capability
from govbridge.persistence import citizen_review
from govbridge.persistence.citizen_review import (
    confirm_review,
    preview_review,
)
from govbridge.persistence.database import connect_database
from govbridge.persistence.repository import (
    WorkflowNotFound,
    canonical_json,
    sha256,
)
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)

OWNER = "owner1"

base_workflow = fixtures.workflow


@pytest.fixture(name="reviewable")
def fixture_reviewable(request):
    path, wid = request.getfixturevalue("base_workflow")

    with connect_database(path) as db:
        validation.prepare_handoffs((db, wid))
        validation.validate((db, wid))

    return path, wid


def review_state(db, wid):
    return db.execute(
        """
        SELECT state FROM workflow_steps
        WHERE workflow_id = ?
          AND step_id = 'review'
        """,
        (wid,),
    ).fetchone()[0]


def review_count(db, wid):
    return db.execute(
        """
        SELECT COUNT(*) FROM citizen_reviews
        WHERE workflow_id = ?
        """,
        (wid,),
    ).fetchone()[0]


def confirm(db, wid):
    preview = preview_review(db, wid, OWNER)

    return confirm_review(db, wid, OWNER, preview["review_hash"])


def test_preview_success(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        result = preview_review(db, wid, OWNER)

        review = result["review"]

        assert len(review["handoffs"]) == 4
        assert len(review["validations"]) == 1
        assert review["external_completion_verified"] is False

        assert result["review_hash"] == sha256(canonical_json(review))


def test_preview_read_only(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        first = preview_review(db, wid, OWNER)
        second = preview_review(db, wid, OWNER)

        assert first == second
        assert review_state(db, wid) == "PENDING"
        assert review_count(db, wid) == 0


def test_confirmation_success(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        result = confirm(db, wid)

        assert result["outcome"] == "LOCAL_REVIEW_CONFIRMED"
        assert result["external_completion_verified"] is False
        assert review_state(db, wid) == "COMPLETED"
        assert review_count(db, wid) == 1


def test_persisted_review(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        result = confirm(db, wid)

    with connect_database(path) as db:
        row = db.execute("SELECT * FROM citizen_reviews").fetchone()

        assert row["actor_id"] == OWNER
        assert row["review_hash"] == result["review_hash"]
        assert sha256(row["review_json"]) == row["review_hash"]

        review = json.loads(row["review_json"])

        assert review["external_completion_verified"] is False


def test_wrong_hash(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        with pytest.raises(AuthorizationRequired):
            confirm_review(db, wid, OWNER, "0" * 64)

        assert review_state(db, wid) == "PENDING"
        assert review_count(db, wid) == 0


def test_wrong_owner(reviewable):
    path, wid = reviewable

    with connect_database(path) as db, pytest.raises(WorkflowNotFound):
        preview_review(db, wid, "other_owner")


def test_confirmation_wrong_owner(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        preview = preview_review(db, wid, OWNER)

        with pytest.raises(WorkflowNotFound):
            confirm_review(
                db,
                wid,
                "other_owner",
                preview["review_hash"],
            )


def test_wrong_revision(reviewable):
    path, wid = reviewable

    with connect_database(path) as db, pytest.raises(AuthorizationRequired):
        preview_review(db, wid, OWNER, revision=2)


def test_unknown_step(reviewable):
    path, wid = reviewable

    with connect_database(path) as db, pytest.raises(WorkflowNotFound):
        preview_review(db, wid, OWNER, step_id="unknown")


def test_missing_validation(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        validation.prepare_handoffs((db, wid))

        with pytest.raises(DependencyIncomplete):
            preview_review(db, wid, OWNER)


def test_replay_denied(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        preview = preview_review(db, wid, OWNER)

        confirm_review(db, wid, OWNER, preview["review_hash"])

        with pytest.raises(AuthorizationRequired):
            confirm_review(db, wid, OWNER, preview["review_hash"])

        assert review_count(db, wid) == 1


def test_capability_change(reviewable, monkeypatch):
    path, wid = reviewable

    with connect_database(path) as db:
        preview = preview_review(db, wid, OWNER)

        def unavailable(provider, operation):
            return Capability(
                provider=provider,
                operation=operation,
                mode="UNAVAILABLE",
            )

        monkeypatch.setattr(
            citizen_review,
            "capabilities",
            unavailable,
        )

        with pytest.raises(AuthorizationRequired):
            confirm_review(db, wid, OWNER, preview["review_hash"])

        assert review_count(db, wid) == 0


def test_provider_states_unchanged(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)

        states = db.execute(
            """
            SELECT DISTINCT state FROM workflow_steps
            WHERE workflow_id = ?
              AND kind = 'provider'
            """,
            (wid,),
        ).fetchall()

        assert {row[0] for row in states} == {"AWAITING_USER"}


def test_workflow_not_automatically_completed(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)

        state = db.execute(
            "SELECT state FROM workflows WHERE id = ?",
            (wid,),
        ).fetchone()[0]

        assert state == "EXECUTING"


def test_confirmation_rollback(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        db.execute(
            """
            CREATE TEMP TRIGGER reject_review
            BEFORE INSERT ON citizen_reviews
            BEGIN
                SELECT RAISE(ABORT, 'Test failure');
            END
            """
        )

        with pytest.raises(sqlite3.IntegrityError):
            confirm(db, wid)

        assert review_state(db, wid) == "PENDING"
        assert review_count(db, wid) == 0


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE citizen_reviews SET confirmed_at = 2000",
        "DELETE FROM citizen_reviews",
        ("INSERT OR REPLACE INTO citizen_reviews SELECT * FROM citizen_reviews"),
    ],
)
def test_immutable_review(reviewable, statement):
    path, wid = reviewable

    with connect_database(path) as db:
        confirm(db, wid)

        with pytest.raises(sqlite3.IntegrityError):
            db.execute(statement)

        assert review_count(db, wid) == 1


@pytest.mark.parametrize("workers", [2, 3])
def test_concurrent_confirmation(reviewable, workers):
    path, wid = reviewable

    with connect_database(path) as db:
        preview = preview_review(db, wid, OWNER)

    barrier = Barrier(workers)

    def worker(_):
        with connect_database(path) as db:
            barrier.wait(timeout=15)

            try:
                confirm_review(
                    db,
                    wid,
                    OWNER,
                    preview["review_hash"],
                )

                return "COMPLETED"

            except AuthorizationRequired:
                return "DENIED"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(worker, range(workers)))

    assert results.count("COMPLETED") == 1
    assert results.count("DENIED") == workers - 1

    with connect_database(path) as db:
        assert review_count(db, wid) == 1
        assert review_state(db, wid) == "COMPLETED"

    print(f"Workers: {workers}, outcomes: {results}")
