"""M6.9 duplicate-execution and restart security acceptance tests.

These tests deliberately reopen the SQLite database between scheduler runs.  A
restart must resume the same durable attempt, and must never create a second
provider effect or second lifecycle audit trail.
"""

import test_claim_crashes as crash_tests

from govbridge.persistence import executor
from govbridge.persistence.database import connect_database
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.scheduler import execute_batch

OWNER = "owner1"
workflow = crash_tests.workflow


def _attempt(path):
    with connect_database(path) as db:
        return dict(db.execute("SELECT * FROM execution_attempts").fetchone())


def test_restart_resumes_one_claim_and_one_effect(workflow, monkeypatch):
    crash_tests.crash_process(workflow, "after_commit")
    path, workflow_id, _ = workflow
    before = _attempt(path)
    calls = []
    original = executor.execute_operation

    def tracked(operation):
        calls.append(operation)
        return original(operation)

    monkeypatch.setattr(executor, "execute_operation", tracked)
    first = execute_batch(path, workflow_id, OWNER)

    # A fresh scheduler invocation models a process restart.
    second = execute_batch(path, workflow_id, OWNER)
    after = _attempt(path)

    assert first.workers[0].attempt_id == before["id"]
    assert second.workers == ()
    assert len(calls) == 1
    assert after["id"] == before["id"]
    with connect_database(path) as db:
        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1
        assert (
            db.execute(
                "SELECT COUNT(*) FROM audit_events WHERE workflow_id = ? AND event_type IN ('DISPATCH_STARTED', 'HANDOFF_PREPARED')",
                (workflow_id,),
            ).fetchone()[0]
            == 2
        )


def test_restart_is_owner_scoped_and_cannot_replay(workflow):
    crash_tests.crash_process(workflow, "after_commit")
    path, workflow_id, _ = workflow
    before = _attempt(path)

    try:
        execute_batch(path, workflow_id, "different-owner")
    except WorkflowNotFound:
        pass
    else:
        raise AssertionError("cross-owner restart unexpectedly succeeded")

    assert _attempt(path) == before
