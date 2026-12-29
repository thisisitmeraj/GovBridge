import pytest
import test_dispatch as fixtures

from govbridge.persistence import executor
from govbridge.persistence.dispatch import begin_dispatch
from govbridge.persistence.execution_lock import (
    ExecutionLockBusy,
    database_identity,
    execution_lock,
)
from govbridge.persistence.transitions import AuthorizationRequired

claimed = fixtures.claimed
OWNER = fixtures.OWNER


def test_executor_contention(claimed, monkeypatch):
    db, wid, aid = claimed

    def forbidden(request):
        pytest.fail("Unexpected adapter invocation")

    monkeypatch.setattr(executor, "execute_operation", forbidden)

    with (
        execution_lock(database_identity(db), aid),
        pytest.raises(AuthorizationRequired),
    ):
        executor.execute_claimed_operation(db, wid, OWNER, aid)

    assert fixtures.state(claimed) == "CLAIMED"


def test_direct_dispatch_contention(claimed):
    db, wid, aid = claimed

    with (
        execution_lock(database_identity(db), aid),
        pytest.raises(AuthorizationRequired),
    ):
        begin_dispatch(db, wid, OWNER, aid)

    assert fixtures.state(claimed) == "CLAIMED"


def test_lock_held_during_adapter(claimed, monkeypatch):
    db, wid, aid = claimed
    original = executor.execute_operation
    calls = []

    def tracked(request):
        with (
            pytest.raises(ExecutionLockBusy),
            execution_lock(database_identity(db), aid),
        ):
            pytest.fail("Execution lock was not held")

        calls.append(request)
        return original(request)

    monkeypatch.setattr(executor, "execute_operation", tracked)

    result = executor.execute_claimed_operation(db, wid, OWNER, aid)

    assert result.state == "AWAITING_USER"
    assert len(calls) == 1


def test_lock_released_after_success(claimed):
    db, wid, aid = claimed

    executor.execute_claimed_operation(db, wid, OWNER, aid)

    with execution_lock(database_identity(db), aid):
        assert fixtures.state(claimed) == "AWAITING_USER"


def test_lock_released_after_failure(claimed, monkeypatch):
    db, wid, aid = claimed

    def fail(request):
        raise RuntimeError("Synthetic adapter failure")

    monkeypatch.setattr(executor, "execute_operation", fail)

    result = executor.execute_claimed_operation(db, wid, OWNER, aid)

    assert result.state == "RECONCILIATION_REQUIRED"

    with execution_lock(database_identity(db), aid):
        assert fixtures.state(claimed) == "RECONCILIATION_REQUIRED"


def test_contention_then_execution(claimed):
    db, wid, aid = claimed

    with (
        execution_lock(database_identity(db), aid),
        pytest.raises(AuthorizationRequired),
    ):
        executor.execute_claimed_operation(db, wid, OWNER, aid)

    result = executor.execute_claimed_operation(db, wid, OWNER, aid)

    assert result.state == "AWAITING_USER"

    assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1
