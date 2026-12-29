import pytest
import test_dispatch as fixtures

from govbridge.persistence import executor
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.execution_lock import (
    database_identity,
    execution_lock,
)
from govbridge.persistence.recovery import (
    RecoveryStatus,
    detect_interruption,
)
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

claimed = fixtures.claimed
OWNER = fixtures.OWNER


def detect(claimed):
    db, wid, aid = claimed

    return detect_interruption(db, wid, OWNER, aid)


def test_claimed_attempt(claimed):
    assert detect(claimed) == RecoveryStatus.CLAIMED


def test_interrupted_dispatch(claimed):
    fixtures.dispatch(claimed)

    assert detect(claimed) == RecoveryStatus.INTERRUPTED


def test_active_dispatch(claimed):
    db, _, aid = claimed

    fixtures.dispatch(claimed)

    with execution_lock(database_identity(db), aid):
        assert detect(claimed) == RecoveryStatus.ACTIVE


def test_locked_claim(claimed):
    db, _, aid = claimed

    with execution_lock(database_identity(db), aid):
        assert detect(claimed) == RecoveryStatus.ACTIVE


def test_completed_handoff_preserved(claimed):
    db, wid, aid = claimed

    executor.execute_claimed_operation(db, wid, OWNER, aid)

    assert detect(claimed) == RecoveryStatus.PRESERVED


def test_uncertain_outcome_preserved(claimed, monkeypatch):
    db, wid, aid = claimed

    def fail(request):
        raise RuntimeError("Synthetic failure")

    monkeypatch.setattr(executor, "execute_operation", fail)

    executor.execute_claimed_operation(db, wid, OWNER, aid)

    assert detect(claimed) == RecoveryStatus.PRESERVED


def test_wrong_owner(claimed):
    db, wid, aid = claimed

    with pytest.raises(WorkflowNotFound):
        detect_interruption(db, wid, "other_owner", aid)


def test_unknown_attempt(claimed):
    db, wid, _ = claimed

    with pytest.raises(WorkflowNotFound):
        detect_interruption(db, wid, OWNER, "unknown")


def test_wrong_revision(claimed):
    db, wid, aid = claimed

    with pytest.raises(AuthorizationRequired):
        detect_interruption(db, wid, OWNER, aid, revision=2)


def test_detection_does_not_mutate(claimed):
    db, wid, _ = claimed

    fixtures.dispatch(claimed)

    before = db.total_changes
    audit_before = list_audit_events(db, wid, OWNER)

    assert detect(claimed) == RecoveryStatus.INTERRUPTED

    assert db.total_changes == before
    assert fixtures.state(claimed) == "DISPATCHING"
    assert list_audit_events(db, wid, OWNER) == audit_before
    assert not db.in_transaction


def test_detection_never_invokes_adapter(claimed, monkeypatch):
    def forbidden(request):
        pytest.fail("Unexpected adapter invocation")

    monkeypatch.setattr(executor, "execute_operation", forbidden)

    fixtures.dispatch(claimed)

    assert detect(claimed) == RecoveryStatus.INTERRUPTED


def test_repeated_detection(claimed):
    fixtures.dispatch(claimed)

    for _ in range(3):
        assert detect(claimed) == RecoveryStatus.INTERRUPTED
