import sqlite3

import pytest
import test_dispatch as fixtures

from govbridge.persistence import consent, executor
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.database import transaction
from govbridge.persistence.dispatch import begin_dispatch
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = fixtures.OWNER
STEP = fixtures.STEP

claimed = fixtures.claimed


def events(db, wid):
    return list_audit_events(db, wid, OWNER, limit=100)


def dispatch_events(db, wid):
    return [
        event for event in events(db, wid) if event["event_type"] == "DISPATCH_STARTED"
    ]


def test_dispatch_event_contract(claimed):
    db, wid, attempt_id = claimed
    before = events(db, wid)

    result = fixtures.dispatch(claimed)

    after = events(db, wid)

    assert after[:-1] == before

    event = after[-1]

    assert event["event_type"] == "DISPATCH_STARTED"
    assert event["workflow_id"] == wid
    assert event["revision"] == 1
    assert event["step_id"] == STEP
    assert event["attempt_id"] == attempt_id
    assert event["actor_kind"] == "SYSTEM"
    assert event["actor_id"] == "govbridge"
    assert event["previous_state"] == "CLAIMED"
    assert event["next_state"] == "DISPATCHING"
    assert event["mode"] == "ASSISTED"
    assert event["outcome"] == "RECORDED"
    assert event["reason_code"] == "DISPATCH_AUTHORIZED"
    assert event["occurred_at"] == 1000
    assert event["approval_id"] is None
    assert event["consent_id"] is None
    assert result.provider_invoked is False


def test_claim_precedes_dispatch(claimed):
    db, wid, attempt_id = claimed

    fixtures.dispatch(claimed)

    recorded = [event for event in events(db, wid) if event["attempt_id"] == attempt_id]

    assert [event["event_type"] for event in recorded] == [
        "OPERATION_CLAIMED",
        "DISPATCH_STARTED",
    ]

    assert recorded[0]["sequence"] < recorded[1]["sequence"]


def test_audit_failure_rolls_back_dispatch(claimed):
    db, wid, _ = claimed
    before = events(db, wid)

    db.execute(
        """
        CREATE TEMP TRIGGER reject_dispatch_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type = 'DISPATCH_STARTED'
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        fixtures.dispatch(claimed)

    assert fixtures.state(claimed) == "CLAIMED"
    assert events(db, wid) == before
    assert not db.in_transaction

    db.execute("DROP TRIGGER reject_dispatch_audit")

    fixtures.dispatch(claimed)

    assert len(dispatch_events(db, wid)) == 1


def test_audit_failure_prevents_adapter_call(claimed, monkeypatch):
    db, wid, attempt_id = claimed
    calls = []

    monkeypatch.setattr(
        executor,
        "execute_operation",
        lambda request: calls.append(request),
    )

    db.execute(
        """
        CREATE TEMP TRIGGER reject_dispatch_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type = 'DISPATCH_STARTED'
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        executor.execute_claimed_operation(db, wid, OWNER, attempt_id)

    assert calls == []
    assert fixtures.state(claimed) == "CLAIMED"
    assert dispatch_events(db, wid) == []


def test_duplicate_dispatch_records_only_denial(claimed):
    db, wid, _ = claimed

    fixtures.dispatch(claimed)
    before = events(db, wid)

    with pytest.raises(AuthorizationRequired):
        fixtures.dispatch(claimed)

    after = events(db, wid)

    assert after[:-1] == before
    assert after[-1]["event_type"] == "AUTHORIZATION_DENIED"
    assert len(dispatch_events(db, wid)) == 1


def test_expired_dispatch_has_no_success_event(claimed, monkeypatch):
    db, wid, _ = claimed

    monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

    with pytest.raises(AuthorizationRequired):
        fixtures.dispatch(claimed)

    assert dispatch_events(db, wid) == []
    assert fixtures.state(claimed) == "CLAIMED"
    assert events(db, wid)[-1]["event_type"] == ("AUTHORIZATION_DENIED")


def test_cross_owner_dispatch_has_no_event(claimed):
    db, wid, attempt_id = claimed
    before = events(db, wid)

    with pytest.raises(WorkflowNotFound):
        begin_dispatch(db, wid, "other_owner", attempt_id)

    assert events(db, wid) == before


def test_fabricated_dispatch_event_rejected(claimed):
    db, wid, attempt_id = claimed
    before = events(db, wid)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "DISPATCH_STARTED",
            step_id=STEP,
            attempt_id=attempt_id,
            previous_state="CLAIMED",
            next_state="DISPATCHING",
            mode="ASSISTED",
        )

    assert events(db, wid) == before


def test_duplicate_dispatch_event_rejected(claimed):
    db, wid, attempt_id = claimed

    fixtures.dispatch(claimed)
    before = events(db, wid)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "DISPATCH_STARTED",
            step_id=STEP,
            attempt_id=attempt_id,
            previous_state="CLAIMED",
            next_state="DISPATCHING",
            mode="ASSISTED",
        )

    assert events(db, wid) == before
