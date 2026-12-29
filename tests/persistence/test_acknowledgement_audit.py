import sqlite3

import pytest
import test_acknowledgement as fixtures

from govbridge.persistence import consent
from govbridge.persistence.acknowledgement import acknowledge_handoff
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.database import transaction
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = fixtures.OWNER
STEP = "ksrtc_search_routes"

base_claimed = fixtures.base_claimed
fixture_handoff = fixtures.fixture_handoff


def events(handoff):
    db, wid, _, _ = handoff
    return list_audit_events(db, wid, OWNER, limit=100)


def test_acknowledgement_event_contract(handoff):
    _db, wid, attempt_id, _ = handoff
    before = events(handoff)

    result = fixtures.acknowledge(handoff)

    after = events(handoff)
    assert after[:-1] == before

    event = after[-1]

    assert event["event_type"] == "HANDOFF_ACKNOWLEDGED"
    assert event["workflow_id"] == wid
    assert event["revision"] == 1
    assert event["step_id"] == STEP
    assert event["attempt_id"] == attempt_id
    assert event["actor_kind"] == "CITIZEN"
    assert event["actor_id"] == OWNER
    assert event["mode"] == "ASSISTED"
    assert event["outcome"] == "RECORDED"
    assert event["reason_code"] == "HANDOFF_REVIEWED"
    assert event["previous_state"] is None
    assert event["next_state"] is None
    assert event["occurred_at"] == 1000
    assert event["approval_id"] is None
    assert event["consent_id"] is None
    assert result.external_completion_verified is False


def test_acknowledgement_event_order(handoff):
    _, _, attempt_id, _ = handoff

    fixtures.acknowledge(handoff)

    recorded = [
        event["event_type"]
        for event in events(handoff)
        if event["attempt_id"] == attempt_id
    ]

    assert recorded == [
        "OPERATION_CLAIMED",
        "DISPATCH_STARTED",
        "HANDOFF_PREPARED",
        "HANDOFF_ACKNOWLEDGED",
    ]


def test_audit_failure_rolls_back_acknowledgement(handoff):
    db, _, attempt_id, _ = handoff
    before = events(handoff)

    db.execute(
        """
        CREATE TEMP TRIGGER reject_acknowledgement_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type = 'HANDOFF_ACKNOWLEDGED'
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        fixtures.acknowledge(handoff)

    assert (
        db.execute(
            """
        SELECT COUNT(*) FROM handoff_acknowledgements
        WHERE attempt_id = ?
        """,
            (attempt_id,),
        ).fetchone()[0]
        == 0
    )

    assert events(handoff) == before
    assert not db.in_transaction

    db.execute("DROP TRIGGER reject_acknowledgement_audit")

    fixtures.acknowledge(handoff)

    assert events(handoff)[-1]["event_type"] == ("HANDOFF_ACKNOWLEDGED")


def test_duplicate_acknowledgement_no_extra_event(handoff):
    fixtures.acknowledge(handoff)
    before = events(handoff)

    with pytest.raises(AuthorizationRequired):
        fixtures.acknowledge(handoff)

    assert events(handoff) == before


def test_wrong_owner_no_event(handoff):
    db, wid, attempt_id, action_hash = handoff
    before = events(handoff)

    with pytest.raises(WorkflowNotFound):
        acknowledge_handoff(db, wid, "other_owner", attempt_id, action_hash)

    assert events(handoff) == before


def test_wrong_hash_no_event(handoff):
    db, wid, attempt_id, _ = handoff
    before = events(handoff)

    with pytest.raises(AuthorizationRequired):
        acknowledge_handoff(db, wid, OWNER, attempt_id, "0" * 64)

    assert events(handoff) == before


def test_invalid_timestamp_no_event(handoff, monkeypatch):
    before = events(handoff)

    monkeypatch.setattr(consent, "current_epoch", lambda: 999)

    with pytest.raises(AuthorizationRequired):
        fixtures.acknowledge(handoff)

    assert events(handoff) == before


def record_acknowledgement_event(handoff):
    db, wid, attempt_id, _ = handoff

    with transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "HANDOFF_ACKNOWLEDGED",
            step_id=STEP,
            attempt_id=attempt_id,
            mode="ASSISTED",
        )


def test_fabricated_acknowledgement_event_rejected(handoff):
    before = events(handoff)

    with pytest.raises(sqlite3.IntegrityError):
        record_acknowledgement_event(handoff)

    assert events(handoff) == before


def test_duplicate_acknowledgement_event_rejected(handoff):
    fixtures.acknowledge(handoff)
    before = events(handoff)

    with pytest.raises(sqlite3.IntegrityError):
        record_acknowledgement_event(handoff)

    assert events(handoff) == before
