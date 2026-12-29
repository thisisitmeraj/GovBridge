from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import test_citizen_review as review_tests
import test_concurrent_claims as fixtures
import test_internal_validation as validation

from govbridge.persistence.acknowledgement import acknowledge_handoff
from govbridge.persistence.aggregation import (
    ProgressFacts,
    ProgressStatus,
    derive_progress,
)
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.executor import execute_claimed_operation
from govbridge.persistence.finalization import finalize_workflow
from govbridge.persistence.progress import collect_progress
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.states import WorkflowState
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)

OWNER = "owner1"
STEP = "ksrtc_search_routes"

base_workflow = fixtures.workflow
reviewable = review_tests.fixture_reviewable


def status(db, wid):
    return collect_progress(db, wid, OWNER).status


def workflow_state(db, wid):
    return db.execute(
        "SELECT state FROM workflows WHERE id = ?",
        (wid,),
    ).fetchone()[0]


@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        (
            {"uncertain_outcome": True},
            ProgressStatus.RECONCILIATION_REQUIRED,
        ),
        (
            {"active_execution": True},
            ProgressStatus.EXECUTING,
        ),
        (
            {"approval_required": True},
            ProgressStatus.AWAITING_APPROVAL,
        ),
        (
            {"acknowledgement_required": True},
            ProgressStatus.AWAITING_USER,
        ),
        (
            {"validation_required": True},
            ProgressStatus.VALIDATION_REQUIRED,
        ),
        (
            {"review_required": True},
            ProgressStatus.REVIEW_REQUIRED,
        ),
        (
            {"local_review_confirmed": True},
            ProgressStatus.FINALIZATION_REQUIRED,
        ),
        (
            {"failed_step": True},
            ProgressStatus.BLOCKED,
        ),
        (
            {"blocked_step": True},
            ProgressStatus.BLOCKED,
        ),
    ],
)
def test_policy(flags, expected):
    facts = ProgressFacts(
        workflow_state=WorkflowState.EXECUTING,
        **flags,
    )

    assert derive_progress(facts) == expected


def test_uncertainty_precedence():
    facts = ProgressFacts(
        workflow_state=WorkflowState.EXECUTING,
        uncertain_outcome=True,
        active_execution=True,
        approval_required=True,
        local_review_confirmed=True,
    )

    assert derive_progress(facts) == (ProgressStatus.RECONCILIATION_REQUIRED)


def test_initial_progress(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        assert status(db, wid) == (ProgressStatus.AWAITING_APPROVAL)


def test_complete_lifecycle(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        assert status(db, wid) == (ProgressStatus.AWAITING_APPROVAL)

        validation.prepare_handoffs((db, wid), acknowledge=False)

        assert status(db, wid) == (ProgressStatus.AWAITING_USER)

        attempts = db.execute(
            """
            SELECT id, action_hash
            FROM execution_attempts
            WHERE workflow_id = ?
            """,
            (wid,),
        ).fetchall()

        for attempt in attempts:
            acknowledge_handoff(
                db,
                wid,
                OWNER,
                attempt["id"],
                attempt["action_hash"],
            )

        assert status(db, wid) == (ProgressStatus.VALIDATION_REQUIRED)

        validation.validate((db, wid))

        assert status(db, wid) == (ProgressStatus.REVIEW_REQUIRED)

        review_tests.confirm(db, wid)

        assert status(db, wid) == (ProgressStatus.FINALIZATION_REQUIRED)

        result = finalize_workflow(db, wid, OWNER)

        assert result["state"] == "COMPLETED"
        assert result["external_completion_verified"] is False
        assert status(db, wid) == ProgressStatus.COMPLETED


def test_claimed_progress(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        fixtures.prepare_step(db, wid, STEP)

        approval = fixtures.approve(db, wid, STEP)

        claim_operation(db, wid, OWNER, STEP, approval)

        assert status(db, wid) == ProgressStatus.EXECUTING


def test_progress_read_only(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        changes = db.total_changes

        first = collect_progress(db, wid, OWNER)
        second = collect_progress(db, wid, OWNER)

        assert first == second
        assert db.total_changes == changes


def test_wrong_owner(reviewable):
    path, wid = reviewable

    with connect_database(path) as db, pytest.raises(WorkflowNotFound):
        collect_progress(db, wid, "other_owner")


def test_wrong_revision(reviewable):
    path, wid = reviewable

    with connect_database(path) as db, pytest.raises(AuthorizationRequired):
        collect_progress(db, wid, OWNER, revision=2)


def test_premature_finalization(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        with pytest.raises(DependencyIncomplete):
            finalize_workflow(db, wid, OWNER)

        assert workflow_state(db, wid) == "EXECUTING"


def test_finalization_wrong_owner(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        review_tests.confirm(db, wid)

        with pytest.raises(WorkflowNotFound):
            finalize_workflow(db, wid, "other_owner")


def test_finalization_wrong_revision(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        review_tests.confirm(db, wid)

        with pytest.raises(AuthorizationRequired):
            finalize_workflow(db, wid, OWNER, revision=2)


def test_finalization_replay(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        review_tests.confirm(db, wid)
        finalize_workflow(db, wid, OWNER)

        with pytest.raises(AuthorizationRequired):
            finalize_workflow(db, wid, OWNER)


def test_restart_persistence(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        review_tests.confirm(db, wid)
        finalize_workflow(db, wid, OWNER)

    with connect_database(path) as db:
        assert workflow_state(db, wid) == "COMPLETED"
        assert status(db, wid) == ProgressStatus.COMPLETED


def test_provider_states_preserved(reviewable):
    path, wid = reviewable

    with connect_database(path) as db:
        review_tests.confirm(db, wid)
        finalize_workflow(db, wid, OWNER)

        rows = db.execute(
            """
            SELECT DISTINCT state
            FROM workflow_steps
            WHERE workflow_id = ?
              AND kind = 'provider'
            """,
            (wid,),
        ).fetchall()

        assert {row[0] for row in rows} == {"AWAITING_USER"}


def test_uncertain_execution(base_workflow, monkeypatch):
    from govbridge.persistence import executor

    path, wid = base_workflow

    def fail(_):
        raise RuntimeError("Synthetic adapter failure")

    monkeypatch.setattr(executor, "execute_operation", fail)

    with connect_database(path) as db:
        fixtures.prepare_step(db, wid, STEP)

        approval = fixtures.approve(db, wid, STEP)

        claim = claim_operation(db, wid, OWNER, STEP, approval)

        execute_claimed_operation(db, wid, OWNER, claim.attempt_id)

        assert status(db, wid) == (ProgressStatus.RECONCILIATION_REQUIRED)


@pytest.mark.parametrize("workers", [2, 3])
def test_concurrent_finalization(reviewable, workers):
    path, wid = reviewable

    with connect_database(path) as db:
        review_tests.confirm(db, wid)

    barrier = Barrier(workers)

    def worker(_):
        with connect_database(path) as db:
            barrier.wait(timeout=15)

            try:
                finalize_workflow(db, wid, OWNER)
                return "COMPLETED"

            except AuthorizationRequired:
                return "DENIED"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(worker, range(workers)))

    assert results.count("COMPLETED") == 1
    assert results.count("DENIED") == workers - 1

    with connect_database(path) as db:
        assert workflow_state(db, wid) == "COMPLETED"

    print(f"Workers: {workers}, outcomes: {results}")
