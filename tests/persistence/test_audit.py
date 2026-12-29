import sqlite3

import pytest
import test_concurrent_claims as fixtures
from pydantic import ValidationError

from govbridge.persistence.audit import (
    AuditEvent,
    append_event,
    list_audit_events,
)
from govbridge.persistence.database import (
    connect_database,
    transaction,
)
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = "owner1"

base_workflow = fixtures.workflow


def make_event(**changes):
    data = {
        "event_type": "WORKFLOW_CREATED",
        "reason_code": "WORKFLOW_VALIDATED",
        "actor_kind": "CITIZEN",
        "actor_id": OWNER,
        "next_state": "VALIDATED",
    }

    return AuditEvent.model_validate({**data, **changes})


def record(db, wid, **changes):
    with transaction(db):
        return append_event(db, wid, OWNER, make_event(**changes))


def record_denial_event(db, wid):
    return record(
        db,
        wid,
        event_type="AUTHORIZATION_DENIED",
        reason_code="AUTHORIZATION_REJECTED",
        actor_kind="SYSTEM",
        actor_id="govbridge",
        next_state=None,
        outcome="DENIED",
    )


def test_record_event(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        event_id = record_denial_event(db, wid)

        events = list_audit_events(db, wid, OWNER)

        assert len(events) == len(before) + 1
        assert events[:-1] == before
        assert events[-1]["event_id"] == event_id
        assert events[-1]["actor_id"] == "govbridge"
        assert events[-1]["event_type"] == "AUTHORIZATION_DENIED"


def test_restart_persistence(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        event_id = record_denial_event(db, wid)
        before = list_audit_events(db, wid, OWNER)

    with connect_database(path) as db:
        events = list_audit_events(db, wid, OWNER)

        assert events == before
        assert events[-1]["event_id"] == event_id


def test_transaction_required(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db, pytest.raises(AuthorizationRequired):
        append_event(db, wid, OWNER, make_event())


def test_atomic_rollback(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        event = make_event(
            event_type="AUTHORIZATION_DENIED",
            reason_code="AUTHORIZATION_REJECTED",
            actor_kind="SYSTEM",
            actor_id="govbridge",
            next_state=None,
            outcome="DENIED",
        )

        with pytest.raises(RuntimeError), transaction(db):
            append_event(db, wid, OWNER, event)
            raise RuntimeError("Synthetic failure")

        assert list_audit_events(db, wid, OWNER) == before


def test_cross_owner_read(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        record_denial_event(db, wid)

        with pytest.raises(WorkflowNotFound):
            list_audit_events(db, wid, "other_owner")


def test_cross_owner_write(base_workflow):
    path, wid = base_workflow

    with (
        connect_database(path) as db,
        pytest.raises(WorkflowNotFound),
        transaction(db),
    ):
        append_event(db, wid, "other_owner", make_event())


@pytest.mark.parametrize(
    ("kind", "actor"),
    [
        ("CITIZEN", "other_owner"),
        ("SYSTEM", "unknown_system"),
        ("AGENT", "unknown_agent"),
    ],
)
def test_invalid_actor(base_workflow, kind, actor):
    path, wid = base_workflow

    with connect_database(path) as db, pytest.raises(AuthorizationRequired):
        record(db, wid, actor_kind=kind, actor_id=actor)


def test_allowed_system_identity(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        event_id = record_denial_event(db, wid)

        events = list_audit_events(db, wid, OWNER)

        assert len(events) == len(before) + 1
        assert events[:-1] == before
        assert events[-1]["event_id"] == event_id
        assert events[-1]["actor_id"] == "govbridge"
        assert events[-1]["actor_kind"] == "SYSTEM"
        assert events[-1]["event_type"] == "AUTHORIZATION_DENIED"


@pytest.mark.parametrize(
    "actor",
    ["transport", "documents", "permit"],
)
def test_agent_cannot_impersonate_citizen(base_workflow, actor):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(AuthorizationRequired):
            record(db, wid, actor_kind="AGENT", actor_id=actor)

        assert list_audit_events(db, wid, OWNER) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"event_type": "UNKNOWN_EVENT"},
        {"reason_code": "RAW_SECRET_MARKER"},
        {"actor_kind": "ADMIN"},
        {"mode": "UNKNOWN"},
        {"outcome": "UNKNOWN"},
        {"revision": 0},
        {"revision": True},
        {"raw_prompt": "SYNTHETIC_PRIVATE_MARKER"},
        {"api_key": "SYNTHETIC_SECRET_MARKER"},
        {"document_content": "SYNTHETIC_DOCUMENT_MARKER"},
    ],
)
def test_invalid_event_fields(changes):
    with pytest.raises(ValidationError):
        make_event(**changes)


@pytest.mark.parametrize(
    "field",
    ["previous_state", "next_state"],
)
def test_invalid_state(base_workflow, field):
    path, wid = base_workflow

    with connect_database(path) as db, pytest.raises(AuthorizationRequired):
        record(db, wid, **{field: "PRIVATE_MARKER"})


@pytest.mark.parametrize(
    "changes",
    [
        {"revision": 999},
        {
            "event_type": "APPROVAL_GRANTED",
            "reason_code": "APPROVAL_RECORDED",
            "step_id": "missing_step",
            "approval_id": "a" * 32,
            "next_state": None,
        },
        {
            "event_type": "OPERATION_CLAIMED",
            "reason_code": "CLAIM_ACCEPTED",
            "actor_kind": "SYSTEM",
            "actor_id": "govbridge",
            "step_id": "ksrtc_search_routes",
            "attempt_id": "a" * 32,
            "next_state": "CLAIMED",
            "mode": "ASSISTED",
        },
    ],
)
def test_invalid_correlation(base_workflow, changes):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(sqlite3.IntegrityError):
            record(db, wid, **changes)

        assert list_audit_events(db, wid, OWNER) == before


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_events SET reason_code = 'CHANGED'",
        "DELETE FROM audit_events",
        "INSERT OR REPLACE INTO audit_events SELECT * FROM audit_events",
    ],
)
def test_immutable_events(base_workflow, statement):
    path, wid = base_workflow

    with connect_database(path) as db:
        event_id = record_denial_event(db, wid)
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(sqlite3.IntegrityError):
            db.execute(statement)

        events = list_audit_events(db, wid, OWNER)

        assert events == before
        assert events[-1]["event_id"] == event_id
        assert events[-1]["reason_code"] == "AUTHORIZATION_REJECTED"


def test_pagination(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        expected = [event["event_id"] for event in list_audit_events(db, wid, OWNER)]
        expected.extend(record_denial_event(db, wid) for _ in range(5))

        first = list_audit_events(db, wid, OWNER, limit=2)

        second = list_audit_events(
            db,
            wid,
            OWNER,
            after_sequence=first[-1]["sequence"],
            limit=2,
        )

        third = list_audit_events(
            db,
            wid,
            OWNER,
            after_sequence=second[-1]["sequence"],
        )

        actual = [event["event_id"] for event in first + second + third]

        assert len(first) == 2
        assert len(second) == 2
        assert len(third) == 3
        assert actual == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"limit": 0},
        {"limit": 101},
        {"limit": True},
        {"limit": "10"},
        {"after_sequence": -1},
        {"after_sequence": True},
        {"after_sequence": 2**63},
    ],
)
def test_invalid_pagination(base_workflow, changes):
    path, wid = base_workflow

    with connect_database(path) as db, pytest.raises(ValueError):
        list_audit_events(db, wid, OWNER, **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"reason_code": "APPROVAL_RECORDED"},
        {"outcome": "LOCAL_COMPLETED"},
        {"mode": "LIVE"},
        {"mode": "ASSISTED"},
        {"next_state": "COMPLETED"},
        {"previous_state": "PLANNED"},
        {"step_id": "ksrtc_search_routes"},
        {
            "event_type": "WORKFLOW_TRANSITION",
            "reason_code": "STATE_CHANGED",
            "actor_kind": "SYSTEM",
            "actor_id": "govbridge",
            "previous_state": "COMPLETED",
            "next_state": "EXECUTING",
        },
        {
            "event_type": "APPROVAL_GRANTED",
            "reason_code": "APPROVAL_RECORDED",
            "next_state": None,
        },
        {
            "event_type": "OPERATION_CLAIMED",
            "reason_code": "CLAIM_ACCEPTED",
            "actor_kind": "SYSTEM",
            "actor_id": "govbridge",
            "step_id": "ksrtc_search_routes",
            "next_state": "CLAIMED",
            "mode": "ASSISTED",
        },
    ],
)
def test_invalid_event_semantics(base_workflow, changes):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(AuthorizationRequired):
            record(db, wid, **changes)

        assert list_audit_events(db, wid, OWNER) == before
