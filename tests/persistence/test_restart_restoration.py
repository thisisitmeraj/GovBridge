import pytest
import test_citizen_review as review_tests
import test_concurrent_claims as fixtures
import test_internal_validation as validation

from govbridge.persistence import executor
from govbridge.persistence.acknowledgement import acknowledge_handoff
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.finalization import finalize_workflow
from govbridge.persistence.integrity import verify_graph
from govbridge.persistence.progress import collect_progress
from govbridge.persistence.repository import (
    WorkflowNotFound,
    get_workflow,
    list_steps,
)

OWNER = "owner1"
STEP = "ksrtc_search_routes"

base_workflow = fixtures.workflow


def snapshot(db, wid):
    tables = (
        "workflow_revisions",
        "step_dependencies",
        "approvals",
        "consents",
        "execution_attempts",
        "validation_results",
        "citizen_reviews",
    )

    records = {}

    for table in tables:
        rows = db.execute(
            f"SELECT * FROM {table} WHERE workflow_id = ? ORDER BY rowid",
            (wid,),
        ).fetchall()

        records[table] = [dict(row) for row in rows]

    for table in (
        "execution_evidence",
        "handoff_acknowledgements",
    ):
        rows = db.execute(
            f"""
            SELECT t.* FROM {table} AS t
            JOIN execution_attempts AS e
              ON e.id = t.attempt_id
            WHERE e.workflow_id = ?
            ORDER BY t.attempt_id
            """,
            (wid,),
        ).fetchall()

        records[table] = [dict(row) for row in rows]

    return {
        "workflow": get_workflow(db, wid, OWNER),
        "plan": verify_graph(db, wid, OWNER),
        "steps": list_steps(db, wid, OWNER),
        "progress": collect_progress(db, wid, OWNER),
        "audit": list_audit_events(db, wid, OWNER, limit=100),
        "records": records,
    }


def prepare_checkpoint(db, wid, checkpoint):
    if checkpoint == 0:
        return

    if checkpoint == 1:
        fixtures.prepare_step(db, wid, STEP)
        approval = fixtures.approve(db, wid, STEP)
        claim_operation(db, wid, OWNER, STEP, approval)
        return

    validation.prepare_handoffs(
        (db, wid),
        acknowledge=False,
    )

    if checkpoint == 2:
        return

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

    if checkpoint == 3:
        return

    validation.validate((db, wid))

    if checkpoint == 4:
        return

    review_tests.confirm(db, wid)

    if checkpoint == 5:
        return

    finalize_workflow(db, wid, OWNER)


@pytest.mark.parametrize(
    ("checkpoint", "expected"),
    [
        (0, "AWAITING_APPROVAL"),
        (1, "EXECUTING"),
        (2, "AWAITING_USER"),
        (3, "VALIDATION_REQUIRED"),
        (4, "REVIEW_REQUIRED"),
        (5, "FINALIZATION_REQUIRED"),
        (6, "COMPLETED"),
    ],
)
def test_restart_restoration(
    base_workflow,
    monkeypatch,
    checkpoint,
    expected,
):
    path, wid = base_workflow

    with connect_database(path) as db:
        prepare_checkpoint(db, wid, checkpoint)
        before = snapshot(db, wid)

    calls = []

    def forbidden(operation):
        calls.append(operation)
        pytest.fail("Restoration invoked an adapter")

    monkeypatch.setattr(
        executor,
        "execute_operation",
        forbidden,
    )

    with connect_database(path) as db:
        changes = db.total_changes
        after = snapshot(db, wid)

        assert after == before
        assert after["progress"].status.value == expected
        assert db.total_changes == changes
        assert not db.in_transaction

    assert calls == []


def test_restoration_wrong_owner(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db, pytest.raises(WorkflowNotFound):
        verify_graph(db, wid, "other_owner")


def test_repeated_restoration(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        prepare_checkpoint(db, wid, 2)
        before = snapshot(db, wid)

    for _ in range(3):
        with connect_database(path) as db:
            assert snapshot(db, wid) == before
