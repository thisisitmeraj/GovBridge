import sqlite3
from uuid import uuid4

import pytest
import test_concurrent_claims as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.database import connect_database

OWNER = fixtures.OWNER
base_workflow = fixtures.workflow


def insert_raw(db, wid, **changes):
    data = {
        "event_id": uuid4().hex,
        "workflow_id": wid,
        "revision": 1,
        "actor_id": "govbridge",
        "actor_kind": "SYSTEM",
        "event_type": "AUTHORIZATION_DENIED",
        "occurred_at": 1000,
        "outcome": "DENIED",
        "reason_code": "AUTHORIZATION_REJECTED",
    }

    data.update(changes)

    columns = ", ".join(data)
    placeholders = ", ".join("?" for _ in data)

    db.execute(
        f"INSERT INTO audit_events ({columns}) VALUES ({placeholders})",
        tuple(data.values()),
    )


@pytest.mark.parametrize("sequence", [-1, 0])
def test_invalid_sequence(base_workflow, sequence):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(sqlite3.IntegrityError):
            insert_raw(db, wid, sequence=sequence)

        assert list_audit_events(db, wid, OWNER) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"actor_id": "unknown_system"},
        {"actor_id": ""},
        {"actor_id": "a" * 129},
        {"actor_kind": "AGENT", "actor_id": "transport"},
        {"actor_kind": "CITIZEN", "actor_id": OWNER},
        {"reason_code": "SYNTHETIC_SECRET_MARKER"},
        {"reason_code": "WORKFLOW_VALIDATED"},
        {"outcome": "RECORDED"},
        {"outcome": "LOCAL_COMPLETED"},
        {"previous_state": "VALIDATED"},
        {"next_state": "COMPLETED"},
        {"mode": "LIVE"},
        {"mode": "MOCK"},
        {"mode": "SANDBOX"},
        {"mode": "UNAVAILABLE"},
    ],
)
def test_invalid_raw_event(base_workflow, changes):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(sqlite3.IntegrityError):
            insert_raw(db, wid, **changes)

        assert list_audit_events(db, wid, OWNER) == before


def test_duplicate_workflow_creation(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(sqlite3.IntegrityError):
            insert_raw(
                db,
                wid,
                actor_id=OWNER,
                actor_kind="CITIZEN",
                event_type="WORKFLOW_CREATED",
                reason_code="WORKFLOW_VALIDATED",
                outcome="RECORDED",
                next_state="VALIDATED",
            )

        assert list_audit_events(db, wid, OWNER) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"next_state": "COMPLETED"},
        {"previous_state": None},
        {"previous_state": "AWAITING_APPROVAL"},
        {"step_id": "ksrtc_search_routes"},
        {"mode": "ASSISTED"},
    ],
)
def test_fabricated_workflow_transition(base_workflow, changes):
    path, wid = base_workflow

    data = {
        "event_type": "WORKFLOW_TRANSITION",
        "reason_code": "STATE_CHANGED",
        "outcome": "RECORDED",
        "previous_state": "VALIDATED",
        "next_state": "AWAITING_APPROVAL",
    }

    data.update(changes)

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(sqlite3.IntegrityError):
            insert_raw(db, wid, **data)

        assert list_audit_events(db, wid, OWNER) == before


def test_fabricated_step_transition(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(sqlite3.IntegrityError):
            insert_raw(
                db,
                wid,
                event_type="STEP_TRANSITION",
                reason_code="STATE_CHANGED",
                outcome="RECORDED",
                step_id="ksrtc_search_routes",
                previous_state="PENDING",
                next_state="COMPLETED",
            )

        assert list_audit_events(db, wid, OWNER) == before


@pytest.mark.parametrize("mode", [None, "ASSISTED"])
def test_valid_denial_remains_supported(base_workflow, mode):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        insert_raw(db, wid, mode=mode)

        after = list_audit_events(db, wid, OWNER)

        assert len(after) == len(before) + 1
        assert after[:-1] == before
        assert after[-1]["sequence"] > 0
        assert after[-1]["mode"] == mode
        assert after[-1]["outcome"] == "DENIED"


def test_rejected_secret_not_persisted(base_workflow):
    path, wid = base_workflow
    marker = "SYNTHETIC_PRIVATE_SECRET"

    with connect_database(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            insert_raw(db, wid, reason_code=marker)

        rows = db.execute("SELECT * FROM audit_events").fetchall()

        assert marker not in str([dict(row) for row in rows])

    with connect_database(path) as db:
        events = list_audit_events(db, wid, OWNER)

        assert marker not in str(events)
