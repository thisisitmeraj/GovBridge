import json
import sqlite3

import pytest
import test_dispatch as fixtures

from govbridge.persistence import executor
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.database import transaction
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = fixtures.OWNER
STEP = fixtures.STEP

claimed = fixtures.claimed


def execute(claimed):
    db, wid, attempt_id = claimed

    return executor.execute_claimed_operation(db, wid, OWNER, attempt_id)


def attempt_events(claimed):
    db, wid, attempt_id = claimed

    return [
        event
        for event in list_audit_events(db, wid, OWNER, limit=100)
        if event["attempt_id"] == attempt_id
    ]


def event_types(claimed):
    return [event["event_type"] for event in attempt_events(claimed)]


def test_successful_execution_audit_chain(claimed):
    result = execute(claimed)

    assert event_types(claimed) == [
        "OPERATION_CLAIMED",
        "DISPATCH_STARTED",
        "HANDOFF_PREPARED",
    ]

    event = attempt_events(claimed)[-1]

    assert event["attempt_id"] == result.attempt_id
    assert event["step_id"] == STEP
    assert event["actor_id"] == "govbridge"
    assert event["actor_kind"] == "SYSTEM"
    assert event["previous_state"] == "DISPATCHING"
    assert event["next_state"] == "AWAITING_USER"
    assert event["outcome"] == "AWAITING_USER"
    assert event["mode"] == "ASSISTED"
    assert event["reason_code"] == "HANDOFF_PREPARED"
    assert result.external_completion_verified is False


def test_failed_execution_audit_chain(claimed, monkeypatch):
    def fail(_):
        raise RuntimeError("Synthetic adapter failure")

    monkeypatch.setattr(executor, "execute_operation", fail)

    result = execute(claimed)

    assert result.state == "RECONCILIATION_REQUIRED"

    assert event_types(claimed) == [
        "OPERATION_CLAIMED",
        "DISPATCH_STARTED",
        "RECONCILIATION_REQUIRED",
    ]

    event = attempt_events(claimed)[-1]

    assert event["previous_state"] == "DISPATCHING"
    assert event["next_state"] == "RECONCILIATION_REQUIRED"
    assert event["outcome"] == "RECONCILIATION_REQUIRED"
    assert event["reason_code"] == "ADAPTER_OUTCOME_UNKNOWN"


def test_invalid_response_audit(claimed, monkeypatch):
    monkeypatch.setattr(executor, "execute_operation", lambda _: {})

    execute(claimed)

    assert event_types(claimed)[-1] == ("RECONCILIATION_REQUIRED")

    assert "HANDOFF_PREPARED" not in event_types(claimed)


def test_handoff_audit_excludes_payload(claimed):
    result = execute(claimed)

    serialized = json.dumps(attempt_events(claimed))

    assert result.handoff_url not in serialized
    assert "action_json" not in serialized
    assert "operation_key" not in serialized
    assert "Bengaluru" not in serialized
    assert "Ooty" not in serialized


def test_exception_details_redacted(claimed, monkeypatch):
    secret = "SYNTHETIC_PRIVATE_TOKEN_12345"

    def fail(_):
        raise RuntimeError(secret)

    monkeypatch.setattr(executor, "execute_operation", fail)

    execute(claimed)

    assert secret not in json.dumps(attempt_events(claimed))


@pytest.mark.parametrize(
    "event_type",
    [
        "HANDOFF_PREPARED",
        "RECONCILIATION_REQUIRED",
    ],
)
def test_outcome_audit_failure_rolls_back(claimed, monkeypatch, event_type):
    db, wid, attempt_id = claimed

    if event_type == "RECONCILIATION_REQUIRED":

        def fail(_):
            raise RuntimeError("Synthetic failure")

        monkeypatch.setattr(executor, "execute_operation", fail)

    db.execute(
        f"""
        CREATE TEMP TRIGGER reject_outcome_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type = '{event_type}'
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        execute(claimed)

    assert fixtures.state(claimed) == "DISPATCHING"

    step = db.execute(
        """
        SELECT state FROM workflow_steps
        WHERE workflow_id = ? AND step_id = ?
        """,
        (wid, STEP),
    ).fetchone()

    assert step["state"] == "RUNNING"

    assert (
        db.execute(
            """
        SELECT COUNT(*) FROM execution_evidence
        WHERE attempt_id = ?
        """,
            (attempt_id,),
        ).fetchone()[0]
        == 0
    )

    assert event_types(claimed) == [
        "OPERATION_CLAIMED",
        "DISPATCH_STARTED",
    ]

    assert not db.in_transaction


@pytest.mark.parametrize(
    ("event_type", "next_state"),
    [
        ("HANDOFF_PREPARED", "AWAITING_USER"),
        (
            "RECONCILIATION_REQUIRED",
            "RECONCILIATION_REQUIRED",
        ),
    ],
)
def test_fabricated_outcome_rejected(claimed, event_type, next_state):
    db, wid, attempt_id = claimed

    fixtures.dispatch(claimed)

    before = attempt_events(claimed)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            event_type,
            step_id=STEP,
            attempt_id=attempt_id,
            previous_state="DISPATCHING",
            next_state=next_state,
            mode="ASSISTED",
        )

    assert attempt_events(claimed) == before


def test_duplicate_handoff_event_rejected(claimed):
    db, wid, attempt_id = claimed

    execute(claimed)

    before = attempt_events(claimed)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "HANDOFF_PREPARED",
            step_id=STEP,
            attempt_id=attempt_id,
            previous_state="DISPATCHING",
            next_state="AWAITING_USER",
            mode="ASSISTED",
        )

    assert attempt_events(claimed) == before


def test_repeated_execution_no_duplicate_outcome(
    claimed,
):
    execute(claimed)

    before = attempt_events(claimed)

    with pytest.raises(AuthorizationRequired):
        execute(claimed)

    assert attempt_events(claimed) == before
