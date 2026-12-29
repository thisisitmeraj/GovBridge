"""Restart-boundary regressions for durable dispatch recovery."""

import test_dispatch as fixtures

from govbridge.persistence.database import connect_database
from govbridge.persistence.execution_lock import database_identity
from govbridge.persistence.recovery import RecoveryStatus, recover_interrupted_dispatch

claimed = fixtures.claimed
OWNER = fixtures.OWNER
claimed = fixtures.claimed


def test_interrupted_dispatch_recovers_after_database_restart(claimed):
    db, workflow_id, attempt_id = claimed
    fixtures.dispatch(claimed)
    path = database_identity(db)
    db.close()

    with connect_database(path) as restarted:
        assert (
            recover_interrupted_dispatch(restarted, workflow_id, OWNER, attempt_id)
            == RecoveryStatus.RECONCILIATION_REQUIRED
        )
        assert (
            restarted.execute(
                "SELECT state FROM execution_attempts WHERE id = ?", (attempt_id,)
            ).fetchone()[0]
            == "RECONCILIATION_REQUIRED"
        )


def test_restart_recovery_preserves_revoked_authorization_history(claimed):
    db, workflow_id, attempt_id = claimed
    fixtures.dispatch(claimed)
    path = database_identity(db)
    db.execute(
        "UPDATE approvals SET revoked_at = 1000 WHERE id = "
        "(SELECT approval_id FROM execution_attempts WHERE id = ?)",
        (attempt_id,),
    )
    db.commit()
    db.close()

    with connect_database(path) as restarted:
        assert (
            recover_interrupted_dispatch(restarted, workflow_id, OWNER, attempt_id)
            == RecoveryStatus.RECONCILIATION_REQUIRED
        )
