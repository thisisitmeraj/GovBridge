import pytest
import test_concurrent_claims as fixtures
import test_workflow_progress as progress_tests

from govbridge.persistence import consent
from govbridge.persistence.aggregation import ProgressStatus
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.dispatch import begin_dispatch
from govbridge.persistence.finalization import finalize_workflow
from govbridge.persistence.progress import collect_progress
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)

OWNER = "owner1"
STEP = "ksrtc_search_routes"

base_workflow = fixtures.workflow


@pytest.mark.parametrize(
    ("now", "active"),
    [
        (1000, True),
        (1059, True),
        (1060, False),
        (1061, False),
        (2000, False),
    ],
)
def test_claim_expiry_progress(base_workflow, monkeypatch, now, active):
    path, wid = base_workflow

    with connect_database(path) as db:
        fixtures.prepare_step(db, wid, STEP)
        approval = fixtures.approve(db, wid, STEP)

        claim_operation(db, wid, OWNER, STEP, approval)

        monkeypatch.setattr(consent, "current_epoch", lambda: now)

        progress = collect_progress(db, wid, OWNER)

        assert progress.facts.active_execution is active

        if not active:
            assert progress.facts.blocked_step is True
            assert progress.status != ProgressStatus.EXECUTING


@pytest.mark.parametrize("now", [1060, 1061, 2000])
def test_expired_dispatch_denied(base_workflow, monkeypatch, now):
    path, wid = base_workflow

    with connect_database(path) as db:
        fixtures.prepare_step(db, wid, STEP)
        approval = fixtures.approve(db, wid, STEP)

        claim = claim_operation(db, wid, OWNER, STEP, approval)

        monkeypatch.setattr(consent, "current_epoch", lambda: now)

        with pytest.raises(AuthorizationRequired):
            begin_dispatch(db, wid, OWNER, claim.attempt_id)

        state = db.execute(
            """
            SELECT state
            FROM execution_attempts
            WHERE id = ?
            """,
            (claim.attempt_id,),
        ).fetchone()[0]

        assert state == "CLAIMED"


def test_expired_approval_before_claim(base_workflow, monkeypatch):
    path, wid = base_workflow

    with connect_database(path) as db:
        fixtures.prepare_step(db, wid, STEP)
        approval = fixtures.approve(db, wid, STEP)

        monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

        with pytest.raises(AuthorizationRequired):
            claim_operation(db, wid, OWNER, STEP, approval)

        count = db.execute(
            """
            SELECT COUNT(*)
            FROM execution_attempts
            WHERE workflow_id = ?
            """,
            (wid,),
        ).fetchone()[0]

        assert count == 0


def test_claim_without_review_cannot_finalize(
    base_workflow,
):
    path, wid = base_workflow

    with connect_database(path) as db:
        fixtures.prepare_step(db, wid, STEP)
        approval = fixtures.approve(db, wid, STEP)

        claim_operation(db, wid, OWNER, STEP, approval)

        with pytest.raises(DependencyIncomplete):
            finalize_workflow(db, wid, OWNER)

        assert progress_tests.workflow_state(db, wid) == "EXECUTING"


def test_unstarted_workflow_cannot_finalize(
    base_workflow,
):
    path, wid = base_workflow

    with connect_database(path) as db:
        with pytest.raises(AuthorizationRequired):
            finalize_workflow(db, wid, OWNER)

        assert progress_tests.workflow_state(db, wid) == "AWAITING_APPROVAL"


reviewable = progress_tests.reviewable


def test_finalization_capability_change(reviewable, monkeypatch):
    from govbridge.capabilities import Capability
    from govbridge.persistence import citizen_review

    path, wid = reviewable

    with connect_database(path) as db:
        progress_tests.review_tests.confirm(db, wid)

        def unavailable(provider, operation):
            return Capability(
                provider=provider,
                operation=operation,
                mode="UNAVAILABLE",
                url=None,
            )

        monkeypatch.setattr(
            citizen_review,
            "capabilities",
            unavailable,
        )

        with pytest.raises(AuthorizationRequired):
            finalize_workflow(db, wid, OWNER)

        assert progress_tests.workflow_state(db, wid) == "EXECUTING"


def test_finalization_rollback(reviewable):
    import sqlite3

    path, wid = reviewable

    with connect_database(path) as db:
        progress_tests.review_tests.confirm(db, wid)

        db.execute(
            """
            CREATE TEMP TRIGGER reject_finalization
            AFTER UPDATE OF state ON workflows
            WHEN NEW.state = 'COMPLETED'
            BEGIN
                SELECT RAISE(ABORT, 'Synthetic failure');
            END
            """
        )

        with pytest.raises(sqlite3.IntegrityError):
            finalize_workflow(db, wid, OWNER)

        assert progress_tests.workflow_state(db, wid) == "EXECUTING"

        db.execute("DROP TRIGGER reject_finalization")

        result = finalize_workflow(db, wid, OWNER)

        assert result["state"] == "COMPLETED"


def test_finalization_missing_provider_state(reviewable):
    from govbridge.persistence.repository import (
        WorkflowIntegrityError,
    )

    path, wid = reviewable

    with connect_database(path) as db:
        progress_tests.review_tests.confirm(db, wid)

        db.execute(
            """
            UPDATE workflow_steps
            SET state = 'RECONCILIATION_REQUIRED'
            WHERE workflow_id = ?
              AND step_id = ?
            """,
            (wid, STEP),
        )

        with pytest.raises(WorkflowIntegrityError):
            finalize_workflow(db, wid, OWNER)

        assert progress_tests.workflow_state(db, wid) == "EXECUTING"


def test_generic_completion_bypass(reviewable):
    from govbridge.persistence.states import WorkflowState
    from govbridge.persistence.transitions import (
        transition_workflow,
    )

    path, wid = reviewable

    with connect_database(path) as db:
        progress_tests.review_tests.confirm(db, wid)

        with pytest.raises(AuthorizationRequired):
            transition_workflow(
                db,
                wid,
                OWNER,
                WorkflowState.EXECUTING,
                WorkflowState.COMPLETED,
            )

        assert progress_tests.workflow_state(db, wid) == "EXECUTING"


def test_finalization_without_provider_calls(reviewable, monkeypatch):
    from govbridge.persistence import executor

    path, wid = reviewable

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected provider invocation")

    with connect_database(path) as db:
        progress_tests.review_tests.confirm(db, wid)

        monkeypatch.setattr(
            executor,
            "execute_operation",
            forbidden,
        )

        result = finalize_workflow(db, wid, OWNER)

        assert result["state"] == "COMPLETED"
        assert result["external_completion_verified"] is False
