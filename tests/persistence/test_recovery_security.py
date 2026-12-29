"""M6.9 recovery security regressions."""

import pytest
import test_dispatch as fixtures

from govbridge.persistence import consent, executor
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.dispatch import begin_dispatch
from govbridge.persistence.execution_lock import database_identity, execution_lock
from govbridge.persistence.recovery import (
    RecoveryStatus,
    recover_interrupted_dispatch,
)
from govbridge.persistence.transitions import AuthorizationRequired

claimed = fixtures.claimed


OWNER = fixtures.OWNER


def test_concurrent_recovery_reports_active_executor(claimed):
    db, wid, attempt_id = claimed
    begin_dispatch(db, wid, OWNER, attempt_id)

    with execution_lock(database_identity(db), attempt_id):
        assert (
            recover_interrupted_dispatch(db, wid, OWNER, attempt_id)
            == RecoveryStatus.ACTIVE
        )


def test_recovery_revalidates_current_revision_transactionally(claimed):
    db, wid, attempt_id = claimed
    begin_dispatch(db, wid, OWNER, attempt_id)
    row = db.execute(
        "SELECT plan_json, plan_hash, created_at FROM workflow_revisions WHERE workflow_id = ?",
        (wid,),
    ).fetchone()
    db.execute(
        "INSERT INTO workflow_revisions VALUES (?, ?, ?, ?, ?)",
        (wid, 2, row[0], row[1], row[2] + "x"),
    )

    with pytest.raises(AuthorizationRequired, match="Revision is not current"):
        recover_interrupted_dispatch(db, wid, OWNER, attempt_id, revision=1)

    assert (
        db.execute(
            "SELECT state FROM execution_attempts WHERE id = ?", (attempt_id,)
        ).fetchone()[0]
        == "DISPATCHING"
    )


def test_recovery_does_not_compete_with_active_executor(claimed):
    db, wid, attempt_id = claimed
    begin_dispatch(db, wid, OWNER, attempt_id)

    with execution_lock(database_identity(db), attempt_id):
        status = recover_interrupted_dispatch(db, wid, OWNER, attempt_id)

    assert status is RecoveryStatus.ACTIVE
    assert (
        db.execute(
            "SELECT COUNT(*) FROM execution_evidence WHERE attempt_id = ?",
            (attempt_id,),
        ).fetchone()[0]
        == 0
    )


@pytest.mark.parametrize("change", ["expire", "revoke"])
def test_later_approval_change_does_not_block_reconciliation(
    claimed, monkeypatch, change
):
    db, wid, attempt_id = claimed
    begin_dispatch(db, wid, OWNER, attempt_id)
    if change == "expire":
        monkeypatch.setattr(consent, "current_epoch", lambda: 1060)
    else:
        db.execute(
            "UPDATE approvals SET revoked_at = 1001 WHERE id = "
            "(SELECT approval_id FROM execution_attempts WHERE id = ?)",
            (attempt_id,),
        )
    monkeypatch.setattr(
        executor, "execute_operation", lambda _: pytest.fail("adapter invoked")
    )

    assert (
        recover_interrupted_dispatch(db, wid, OWNER, attempt_id)
        == RecoveryStatus.RECONCILIATION_REQUIRED
    )
    assert (
        db.execute(
            "SELECT COUNT(*) FROM execution_evidence WHERE attempt_id = ?",
            (attempt_id,),
        ).fetchone()[0]
        == 0
    )


def test_recovery_audit_is_single_reconciliation_event(claimed):
    db, wid, attempt_id = claimed
    begin_dispatch(db, wid, OWNER, attempt_id)

    assert (
        recover_interrupted_dispatch(db, wid, OWNER, attempt_id)
        == RecoveryStatus.RECONCILIATION_REQUIRED
    )
    assert (
        recover_interrupted_dispatch(db, wid, OWNER, attempt_id)
        == RecoveryStatus.PRESERVED
    )
    events = [
        event
        for event in list_audit_events(db, wid, OWNER)
        if event["attempt_id"] == attempt_id
    ]
    assert [event["event_type"] for event in events].count("DISPATCH_STARTED") == 1
    assert [event["event_type"] for event in events].count(
        "RECONCILIATION_REQUIRED"
    ) == 1
