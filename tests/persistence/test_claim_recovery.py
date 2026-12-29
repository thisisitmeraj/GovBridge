import pytest
import test_claim_crashes as crash_tests

from govbridge.persistence import consent, executor
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.scheduler import discover_claims, execute_batch

OWNER = "owner1"
STEP = "ksrtc_search_routes"

workflow = crash_tests.workflow


def stored_attempt(path):
    with connect_database(path) as db:
        return dict(db.execute("SELECT * FROM execution_attempts").fetchone())


def test_resume_committed_claim(workflow):
    crash_tests.crash_process(workflow, "after_commit")

    path, wid, _ = workflow
    before = stored_attempt(path)

    with connect_database(path) as db:
        claims = discover_claims(db, wid, OWNER)

        assert len(claims) == 1
        assert claims[0].attempt_id == before["id"]

    batch = execute_batch(path, wid, OWNER)

    assert len(batch.workers) == 1

    worker = batch.workers[0]

    assert worker.status == "RECORDED"
    assert worker.attempt_id == before["id"]
    assert worker.result.state == "AWAITING_USER"
    assert worker.result.external_completion_verified is False

    after = stored_attempt(path)

    for field in (
        "id",
        "operation_key",
        "approval_id",
        "action_hash",
        "claimed_at",
        "attempt_number",
    ):
        assert before[field] == after[field]

    with connect_database(path) as db:
        crash_tests.assert_integrity(db)

        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1


@pytest.mark.parametrize("now", [1060, 1100])
def test_expired_recovery(workflow, monkeypatch, now):
    crash_tests.crash_process(workflow, "after_commit")

    path, wid, _ = workflow
    before = stored_attempt(path)

    monkeypatch.setattr(
        consent,
        "current_epoch",
        lambda: now,
    )

    def forbidden(_):
        pytest.fail("Expired claim invoked adapter")

    monkeypatch.setattr(
        executor,
        "execute_operation",
        forbidden,
    )

    batch = execute_batch(path, wid, OWNER)

    assert len(batch.workers) == 1
    assert batch.workers[0].status == "DENIED"
    assert batch.workers[0].result is None

    assert stored_attempt(path) == before


def test_wrong_owner_recovery(workflow):
    crash_tests.crash_process(workflow, "after_commit")

    path, wid, _ = workflow
    before = stored_attempt(path)

    with pytest.raises(WorkflowNotFound):
        execute_batch(path, wid, "other_owner")

    assert stored_attempt(path) == before


def test_repeated_recovery(workflow, monkeypatch):
    crash_tests.crash_process(workflow, "after_commit")

    path, wid, _ = workflow

    original = executor.execute_operation
    calls = []

    def tracked(operation):
        calls.append(operation)
        return original(operation)

    monkeypatch.setattr(
        executor,
        "execute_operation",
        tracked,
    )

    first = execute_batch(path, wid, OWNER)

    assert len(first.workers) == 1
    assert first.workers[0].status == "RECORDED"

    for _ in range(3):
        batch = execute_batch(path, wid, OWNER)
        assert batch.workers == ()

    assert len(calls) == 1

    with connect_database(path) as db:
        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1

        assert db.execute("SELECT COUNT(*) FROM execution_evidence").fetchone()[0] == 1

        for event in (
            "OPERATION_CLAIMED",
            "DISPATCH_STARTED",
            "HANDOFF_PREPARED",
        ):
            count = db.execute(
                "SELECT COUNT(*) FROM audit_events "
                "WHERE workflow_id = ? AND event_type = ?",
                (wid, event),
            ).fetchone()[0]

            assert count == 1


@pytest.mark.parametrize(
    "boundary",
    [
        "before_consumption",
        "after_consumption",
        "after_insert",
    ],
)
def test_uncommitted_recovery(workflow, boundary):
    crash_tests.crash_process(workflow, boundary)

    path, wid, approval_id = workflow

    with connect_database(path) as db:
        crash_tests.assert_integrity(db)

        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 0

        claim = claim_operation(
            db,
            wid,
            OWNER,
            STEP,
            approval_id,
        )

    batch = execute_batch(path, wid, OWNER)

    assert len(batch.workers) == 1
    assert batch.workers[0].attempt_id == claim.attempt_id
    assert batch.workers[0].status == "RECORDED"
    assert batch.workers[0].result.state == "AWAITING_USER"
