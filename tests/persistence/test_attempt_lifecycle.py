import sqlite3
from itertools import product

import pytest

from govbridge.persistence import consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
)
from govbridge.persistence.attempts import (
    AttemptState,
    validate_attempt_transition,
)
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import create_workflow
from govbridge.persistence.states import (
    InvalidTransition,
    StepState,
    WorkflowState,
)
from govbridge.persistence.transitions import (
    transition_step,
    transition_workflow,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints

ALLOWED = {
    ("CLAIMED", "DISPATCHING"),
    ("CLAIMED", "FAILED"),
    ("DISPATCHING", "AWAITING_USER"),
    ("DISPATCHING", "FAILED"),
    ("DISPATCHING", "RECONCILIATION_REQUIRED"),
}

PAIRS = list(product(AttemptState, repeat=2))


@pytest.mark.parametrize("current,target", PAIRS)
def test_python_transition(current, target):
    if (current, target) in ALLOWED:
        validate_attempt_transition(current, target)
    else:
        with pytest.raises(InvalidTransition):
            validate_attempt_transition(current, target)


@pytest.fixture
def attempt(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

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

    owner = "owner1"
    step = "ksrtc_search_routes"

    with connect_database(tmp_path / "test.db") as db:
        migrate(db)

        wid = create_workflow(db, owner, coordinate(intent).plan)

        transition_workflow(
            db,
            wid,
            owner,
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
        )

        transition_step(
            db,
            wid,
            owner,
            step,
            StepState.PENDING,
            StepState.AWAITING_APPROVAL,
        )

        preview = preview_action(db, wid, owner, step)

        aid = grant_approval(
            db,
            wid,
            owner,
            step,
            preview["action_hash"],
            60,
        )

        result = claim_operation(db, wid, owner, step, aid)

        yield db, result.attempt_id


@pytest.mark.parametrize("current,target", PAIRS)
def test_database_transition(attempt, current, target):
    db, attempt_id = attempt

    # Establish synthetic initial state.
    # Only the isolated test database is modified.
    trigger = db.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'validate_attempt_transition'"
    ).fetchone()[0]

    db.execute("DROP TRIGGER validate_attempt_transition")

    db.execute(
        "UPDATE execution_attempts SET state = ? WHERE id = ?",
        (current, attempt_id),
    )

    db.execute(trigger)

    def update():
        db.execute(
            "UPDATE execution_attempts SET state = ? WHERE id = ?",
            (target, attempt_id),
        )

    if (current, target) in ALLOWED:
        update()
        expected = target
    else:
        with pytest.raises(sqlite3.IntegrityError):
            update()

        expected = current

    actual = db.execute(
        "SELECT state FROM execution_attempts WHERE id = ?",
        (attempt_id,),
    ).fetchone()[0]

    assert actual == expected


def test_timestamp_cannot_move_backward(attempt):
    db, attempt_id = attempt

    db.execute(
        "UPDATE execution_attempts SET updated_at = 1100 WHERE id = ?",
        (attempt_id,),
    )

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE execution_attempts SET updated_at = 1050 WHERE id = ?",
            (attempt_id,),
        )


def test_timestamp_can_advance(attempt):
    db, attempt_id = attempt

    db.execute(
        "UPDATE execution_attempts SET updated_at = 1100 WHERE id = ?",
        (attempt_id,),
    )

    assert (
        db.execute(
            "SELECT updated_at FROM execution_attempts WHERE id = ?",
            (attempt_id,),
        ).fetchone()[0]
        == 1100
    )
