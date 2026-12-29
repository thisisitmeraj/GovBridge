import os
import subprocess
import sys
from pathlib import Path

import pytest

from govbridge.persistence import consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
)
from govbridge.persistence.claims import (
    DuplicateClaim,
    claim_operation,
)
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import create_workflow
from govbridge.persistence.states import StepState, WorkflowState
from govbridge.persistence.transitions import (
    transition_step,
    transition_workflow,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints

OWNER = "owner1"
STEP = "ksrtc_search_routes"

CHILD = """
import os
import sys
from pathlib import Path

from govbridge.persistence import consent
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database

path, wid, aid, boundary = sys.argv[1:]

consent.current_epoch = lambda: 1000

with connect_database(Path(path)) as db:
    db.create_function(
        "crash_now",
        0,
        lambda: os._exit(91),
    )

    if boundary == "before_consumption":
        db.execute('''
            CREATE TEMP TRIGGER crash_test
            BEFORE UPDATE OF consumed_at ON approvals
            BEGIN
                SELECT crash_now();
            END
        ''')

    elif boundary == "after_consumption":
        db.execute('''
            CREATE TEMP TRIGGER crash_test
            AFTER UPDATE OF consumed_at ON approvals
            BEGIN
                SELECT crash_now();
            END
        ''')

    elif boundary == "after_insert":
        db.execute('''
            CREATE TEMP TRIGGER crash_test
            AFTER INSERT ON execution_attempts
            BEGIN
                SELECT crash_now();
            END
        ''')

    claim_operation(
        db,
        wid,
        "owner1",
        "ksrtc_search_routes",
        aid,
    )

    if boundary == "after_commit":
        os._exit(91)

    raise RuntimeError("Crash boundary not reached")
"""


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

    path = tmp_path / "crash.db"

    intent = CitizenIntent(
        goal="Travel from Bengaluru to Ooty",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-15",
            travel="both",
        ),
    )

    with connect_database(path) as db:
        migrate(db)

        wid = create_workflow(db, OWNER, coordinate(intent).plan)

        transition_workflow(
            db,
            wid,
            OWNER,
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
        )

        transition_step(
            db,
            wid,
            OWNER,
            STEP,
            StepState.PENDING,
            StepState.AWAITING_APPROVAL,
        )

        preview = preview_action(db, wid, OWNER, STEP)

        aid = grant_approval(
            db,
            wid,
            OWNER,
            STEP,
            preview["action_hash"],
            60,
        )

    return path, wid, aid


def crash_process(workflow, boundary):
    path, wid, aid = workflow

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

    print(f"Process terminated at: {boundary}")


def assert_integrity(db):
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    assert db.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize(
    "boundary",
    [
        "before_consumption",
        "after_consumption",
        "after_insert",
    ],
)
def test_uncommitted_claim_crash(workflow, boundary):
    crash_process(workflow, boundary)

    path, wid, aid = workflow

    with connect_database(path) as db:
        assert_integrity(db)

        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 0

        assert (
            db.execute(
                "SELECT consumed_at FROM approvals WHERE id = ?",
                (aid,),
            ).fetchone()[0]
            is None
        )

        assert (
            db.execute(
                "SELECT state FROM workflows WHERE id = ?",
                (wid,),
            ).fetchone()[0]
            == "AWAITING_APPROVAL"
        )

        assert (
            db.execute(
                "SELECT state FROM workflow_steps "
                "WHERE workflow_id = ? AND step_id = ?",
                (wid, STEP),
            ).fetchone()[0]
            == "AWAITING_APPROVAL"
        )

        result = claim_operation(db, wid, OWNER, STEP, aid)

        assert result.state == "CLAIMED"
        assert result.dispatched is False


def test_committed_claim_survives_crash(workflow):
    crash_process(workflow, "after_commit")

    path, wid, aid = workflow

    with connect_database(path) as db:
        assert_integrity(db)

        attempt = db.execute("SELECT * FROM execution_attempts").fetchone()

        assert attempt["state"] == "CLAIMED"
        assert attempt["approval_id"] == aid

        assert (
            db.execute(
                "SELECT consumed_at FROM approvals WHERE id = ?",
                (aid,),
            ).fetchone()[0]
            == 1000
        )

        assert (
            db.execute(
                "SELECT state FROM workflows WHERE id = ?",
                (wid,),
            ).fetchone()[0]
            == "EXECUTING"
        )

        assert (
            db.execute(
                "SELECT state FROM workflow_steps "
                "WHERE workflow_id = ? AND step_id = ?",
                (wid, STEP),
            ).fetchone()[0]
            == "RUNNING"
        )

        with pytest.raises(DuplicateClaim):
            claim_operation(db, wid, OWNER, STEP, aid)

        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1
