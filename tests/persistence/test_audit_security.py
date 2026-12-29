import pytest
import test_concurrent_claims as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.database import connect_database
from govbridge.persistence.denial_audit import record_denial
from govbridge.persistence.repository import (
    WorkflowNotFound,
    create_workflow,
    load_plan,
)

OWNER = fixtures.OWNER
OTHER = "owner2"

base_workflow = fixtures.workflow

AUDIT_FIELDS = {
    "sequence",
    "event_id",
    "workflow_id",
    "revision",
    "step_id",
    "attempt_id",
    "actor_id",
    "actor_kind",
    "event_type",
    "occurred_at",
    "previous_state",
    "next_state",
    "mode",
    "outcome",
    "reason_code",
    "consent_id",
    "approval_id",
}


def test_multiple_owner_isolation(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        plan = load_plan(db, wid, OWNER)
        other = create_workflow(db, OTHER, plan)

        first = list_audit_events(db, wid, OWNER)
        second = list_audit_events(db, other, OTHER)

        assert all(e["workflow_id"] == wid for e in first)
        assert all(e["workflow_id"] == other for e in second)

        with pytest.raises(WorkflowNotFound):
            list_audit_events(db, other, OWNER)

        with pytest.raises(WorkflowNotFound):
            list_audit_events(db, wid, OTHER)


def test_interleaved_workflow_pagination(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        plan = load_plan(db, wid, OWNER)
        second = create_workflow(db, OWNER, plan)

        for _ in range(5):
            record_denial(db, wid, OWNER, 1)
            record_denial(db, second, OWNER, 1)

        expected = list_audit_events(db, wid, OWNER)
        actual = []
        cursor = 0

        while True:
            page = list_audit_events(
                db,
                wid,
                OWNER,
                after_sequence=cursor,
                limit=2,
            )

            if not page:
                break

            assert len(page) <= 2
            actual.extend(page)
            cursor = page[-1]["sequence"]

        assert actual == expected
        assert len(actual) == 7

        assert all(e["workflow_id"] == wid for e in actual)


def test_pagination_over_maximum_page_size(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        for _ in range(105):
            record_denial(db, wid, OWNER, 1)

        first = list_audit_events(db, wid, OWNER, limit=100)

        second = list_audit_events(
            db,
            wid,
            OWNER,
            after_sequence=first[-1]["sequence"],
            limit=100,
        )

        assert len(first) == 100
        assert len(second) == 7

        ids = {e["event_id"] for e in first + second}

        assert len(ids) == 107


def test_maximum_sqlite_cursor(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        assert (
            list_audit_events(
                db,
                wid,
                OWNER,
                after_sequence=2**63 - 1,
            )
            == []
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"after_sequence": 1.5},
        {"after_sequence": "1"},
        {"after_sequence": None},
        {"limit": 1.5},
        {"limit": None},
        {"limit": -1},
    ],
)
def test_additional_invalid_pagination(base_workflow, changes):
    path, wid = base_workflow

    with connect_database(path) as db, pytest.raises(ValueError):
        list_audit_events(db, wid, OWNER, **changes)


@pytest.mark.parametrize(
    "payload",
    [
        "' OR 1=1 --",
        "' UNION SELECT NULL --",
        "owner1' --",
    ],
)
def test_sql_injection_resistance(base_workflow, payload):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(WorkflowNotFound):
            list_audit_events(db, wid, payload)

        with pytest.raises(WorkflowNotFound):
            list_audit_events(db, payload, OWNER)

        assert list_audit_events(db, wid, OWNER) == before


def test_explicit_audit_field_allowlist(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        events = list_audit_events(db, wid, OWNER)

        assert events

        for event in events:
            assert set(event) == AUDIT_FIELDS


def test_future_column_not_exposed(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        db.execute(
            "ALTER TABLE audit_events "
            "ADD COLUMN private_metadata TEXT "
            "DEFAULT 'SYNTHETIC_PRIVATE_MARKER'"
        )

        raw = db.execute(
            "SELECT private_metadata FROM audit_events WHERE workflow_id = ?",
            (wid,),
        ).fetchone()[0]

        assert raw == "SYNTHETIC_PRIVATE_MARKER"

        events = list_audit_events(db, wid, OWNER)

        for event in events:
            assert set(event) == AUDIT_FIELDS
            assert "private_metadata" not in event
            assert raw not in str(event)


def test_pagination_during_new_inserts(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        first = list_audit_events(db, wid, OWNER, limit=1)
        cursor = first[-1]["sequence"]

        with connect_database(path) as writer:
            for _ in range(3):
                record_denial(writer, wid, OWNER, 1)

        remaining = list_audit_events(
            db,
            wid,
            OWNER,
            after_sequence=cursor,
        )

        combined = first + remaining
        expected = list_audit_events(db, wid, OWNER)

        assert combined == expected
        assert len(combined) == 5

        sequences = [e["sequence"] for e in combined]

        assert sequences == sorted(set(sequences))
