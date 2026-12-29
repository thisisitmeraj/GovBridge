import os
import subprocess
import sys
from pathlib import Path

import pytest
import test_claim_crashes as crash_tests
import test_dispatch as fixtures

from govbridge.persistence import executor
from govbridge.persistence.execution_lock import database_identity
from govbridge.persistence.recovery import (
    RecoveryStatus,
    recover_interrupted_dispatch,
)
from govbridge.persistence.transitions import AuthorizationRequired

claimed = fixtures.claimed
OWNER = fixtures.OWNER

CHILD = """
import os
import sys
from pathlib import Path

from govbridge.persistence import consent, executor
from govbridge.persistence.database import connect_database

path, wid, aid, boundary = sys.argv[1:]

consent.current_epoch = lambda: 1000

with connect_database(Path(path)) as db:
    db.create_function(
        "crash_now", 0, lambda: os._exit(91)
    )

    if boundary == "before_dispatch":
        os._exit(91)

    if boundary == "uncommitted_dispatch":
        db.execute('''
            CREATE TEMP TRIGGER crash_dispatch
            AFTER UPDATE OF state ON execution_attempts
            WHEN NEW.state = 'DISPATCHING'
            BEGIN
                SELECT crash_now();
            END
        ''')

    elif boundary == "after_dispatch":
        original = executor._begin_dispatch

        def crash_after_dispatch(*args, **kwargs):
            original(*args, **kwargs)
            os._exit(91)

        executor._begin_dispatch = crash_after_dispatch

    elif boundary == "during_adapter":
        def crash_adapter(operation):
            os._exit(91)

        executor.execute_operation = crash_adapter

    elif boundary == "uncommitted_outcome":
        db.execute('''
            CREATE TEMP TRIGGER crash_outcome
            AFTER INSERT ON execution_evidence
            BEGIN
                SELECT crash_now();
            END
        ''')

    elif boundary == "after_outcome":
        original = executor._persist_outcome

        def crash_after_outcome(*args, **kwargs):
            original(*args, **kwargs)
            os._exit(91)

        executor._persist_outcome = crash_after_outcome

    executor.execute_claimed_operation(
        db, wid, "owner1", aid
    )

    raise RuntimeError("Crash boundary not reached")
"""


def crash_executor(claimed, boundary):
    db, wid, aid = claimed
    path = database_identity(db)

    root = Path(__file__).resolve().parents[2]

    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "src")

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            CHILD,
            str(path),
            wid,
            aid,
            boundary,
        ],
        env=env,
        cwd=root,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 91, result.stderr


def event_count(db, aid, event):
    return db.execute(
        """
        SELECT COUNT(*)
        FROM audit_events
        WHERE attempt_id = ?
          AND event_type = ?
        """,
        (aid, event),
    ).fetchone()[0]


@pytest.mark.parametrize(
    "boundary",
    [
        "before_dispatch",
        "uncommitted_dispatch",
    ],
)
def test_crash_before_dispatch_commit(claimed, boundary):
    db, wid, aid = claimed

    crash_executor(claimed, boundary)

    crash_tests.assert_integrity(db)

    assert fixtures.state(claimed) == "CLAIMED"

    assert event_count(db, aid, "DISPATCH_STARTED") == 0

    assert recover_interrupted_dispatch(db, wid, OWNER, aid) == RecoveryStatus.CLAIMED

    result = executor.execute_claimed_operation(db, wid, OWNER, aid)

    assert result.state == "AWAITING_USER"
    assert result.external_completion_verified is False

    assert event_count(db, aid, "DISPATCH_STARTED") == 1


@pytest.mark.parametrize(
    "boundary",
    [
        "after_dispatch",
        "during_adapter",
        "uncommitted_outcome",
    ],
)
def test_interrupted_executor(claimed, boundary, monkeypatch):
    db, wid, aid = claimed

    crash_executor(claimed, boundary)

    crash_tests.assert_integrity(db)

    assert fixtures.state(claimed) == "DISPATCHING"

    assert event_count(db, aid, "DISPATCH_STARTED") == 1

    assert event_count(db, aid, "HANDOFF_PREPARED") == 0

    assert db.execute("SELECT COUNT(*) FROM execution_evidence").fetchone()[0] == 0

    def forbidden(operation):
        pytest.fail("Interrupted operation redispatched")

    monkeypatch.setattr(executor, "execute_operation", forbidden)

    assert (
        recover_interrupted_dispatch(db, wid, OWNER, aid)
        == RecoveryStatus.RECONCILIATION_REQUIRED
    )

    assert fixtures.state(claimed) == ("RECONCILIATION_REQUIRED")

    assert recover_interrupted_dispatch(db, wid, OWNER, aid) == RecoveryStatus.PRESERVED

    assert event_count(db, aid, "RECONCILIATION_REQUIRED") == 1

    with pytest.raises(AuthorizationRequired):
        executor.execute_claimed_operation(db, wid, OWNER, aid)

    assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1

    crash_tests.assert_integrity(db)


def test_committed_outcome_survives_crash(claimed, monkeypatch):
    db, wid, aid = claimed

    crash_executor(claimed, "after_outcome")

    crash_tests.assert_integrity(db)

    assert fixtures.state(claimed) == "AWAITING_USER"

    before = executor.get_execution_evidence(db, wid, OWNER, aid)

    def forbidden(operation):
        pytest.fail("Completed handoff redispatched")

    monkeypatch.setattr(executor, "execute_operation", forbidden)

    assert recover_interrupted_dispatch(db, wid, OWNER, aid) == RecoveryStatus.PRESERVED

    assert executor.get_execution_evidence(db, wid, OWNER, aid) == before

    assert before["external_completion_verified"] == 0

    assert event_count(db, aid, "HANDOFF_PREPARED") == 1

    assert event_count(db, aid, "RECONCILIATION_REQUIRED") == 0

    with pytest.raises(AuthorizationRequired):
        executor.execute_claimed_operation(db, wid, OWNER, aid)
