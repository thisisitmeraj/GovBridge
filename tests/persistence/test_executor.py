import sqlite3

import pytest
import test_dispatch

from govbridge.persistence import executor
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    StaleState,
)


@pytest.fixture(name="shared_claimed")
def fixture_shared_claimed(request):
    return request.getfixturevalue("dispatch_claimed")


dispatch_claimed = test_dispatch.claimed


def execute(shared_claimed):
    db, wid, attempt_id = shared_claimed

    return executor.execute_claimed_operation(db, wid, "owner1", attempt_id)


def attempt_state(shared_claimed):
    db, _, attempt_id = shared_claimed

    return db.execute(
        "SELECT state FROM execution_attempts WHERE id = ?",
        (attempt_id,),
    ).fetchone()[0]


def step_state(shared_claimed):
    db, wid, _ = shared_claimed

    return db.execute(
        "SELECT state FROM workflow_steps "
        "WHERE workflow_id = ? "
        "AND step_id = 'ksrtc_search_routes'",
        (wid,),
    ).fetchone()[0]


def test_successful_handoff(shared_claimed):
    result = execute(shared_claimed)

    assert result.state == "AWAITING_USER"
    assert result.outcome_code == "HANDOFF_PREPARED"
    assert result.handoff_url == "https://ksrtc.in/"
    assert result.external_completion_verified is False

    assert attempt_state(shared_claimed) == "AWAITING_USER"
    assert step_state(shared_claimed) == "AWAITING_USER"


def test_duplicate_execution(shared_claimed):
    execute(shared_claimed)

    with pytest.raises(AuthorizationRequired):
        execute(shared_claimed)


def test_adapter_invoked_once(shared_claimed, monkeypatch):
    original = executor.execute_operation
    calls = []

    def tracked(request):
        calls.append(request)
        return original(request)

    monkeypatch.setattr(executor, "execute_operation", tracked)

    execute(shared_claimed)

    with pytest.raises(AuthorizationRequired):
        execute(shared_claimed)

    assert len(calls) == 1


def test_adapter_exception(shared_claimed, monkeypatch):
    def fail(_):
        raise RuntimeError("Synthetic adapter failure")

    monkeypatch.setattr(executor, "execute_operation", fail)

    result = execute(shared_claimed)

    assert result.state == "RECONCILIATION_REQUIRED"
    assert result.handoff_url is None

    assert attempt_state(shared_claimed) == "RECONCILIATION_REQUIRED"

    assert step_state(shared_claimed) == "RECONCILIATION_REQUIRED"


def test_invalid_response(shared_claimed, monkeypatch):
    monkeypatch.setattr(
        executor,
        "execute_operation",
        lambda _: {},
    )

    result = execute(shared_claimed)

    assert result.state == "RECONCILIATION_REQUIRED"
    assert result.handoff_url is None


def test_outcome_persisted(shared_claimed):
    db, _, attempt_id = shared_claimed

    execute(shared_claimed)

    row = db.execute(
        "SELECT outcome_code FROM execution_attempts WHERE id = ?",
        (attempt_id,),
    ).fetchone()

    assert row[0] == "HANDOFF_PREPARED"


def test_atomic_outcome_rollback(shared_claimed):
    db, _, _ = shared_claimed

    db.execute(
        """
        CREATE TEMP TRIGGER synthetic_failure
        BEFORE UPDATE OF state ON workflow_steps
        WHEN NEW.state = 'AWAITING_USER'
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic failure');
        END;
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        execute(shared_claimed)

    assert attempt_state(shared_claimed) == "DISPATCHING"
    assert step_state(shared_claimed) == "RUNNING"


def test_stale_step_rollback(shared_claimed, monkeypatch):
    db, wid, _ = shared_claimed

    original = executor.execute_operation

    def change_step(request):
        result = original(request)

        db.execute(
            "UPDATE workflow_steps SET state = 'FAILED' "
            "WHERE workflow_id = ? "
            "AND step_id = 'ksrtc_search_routes'",
            (wid,),
        )

        return result

    monkeypatch.setattr(executor, "execute_operation", change_step)

    with pytest.raises(StaleState):
        execute(shared_claimed)

    assert attempt_state(shared_claimed) == "DISPATCHING"


def test_handoff_does_not_complete_workflow(shared_claimed):
    db, wid, _ = shared_claimed

    execute(shared_claimed)

    row = db.execute(
        "SELECT state FROM workflows WHERE id = ?",
        (wid,),
    ).fetchone()

    assert row[0] == "EXECUTING"
