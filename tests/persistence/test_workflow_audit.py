import sqlite3

import pytest
import test_concurrent_claims as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.database import connect_database
from govbridge.persistence.repository import (
    create_workflow,
    load_plan,
)

OWNER = "owner1"

base_workflow = fixtures.workflow


def test_creation_audit(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        events = list_audit_events(db, wid, OWNER)

        assert [event["event_type"] for event in events] == [
            "WORKFLOW_CREATED",
            "WORKFLOW_TRANSITION",
        ]

        event = events[0]

        assert event["event_type"] == "WORKFLOW_CREATED"
        assert event["actor_kind"] == "CITIZEN"
        assert event["actor_id"] == OWNER
        assert event["workflow_id"] == wid
        assert event["revision"] == 1
        assert event["previous_state"] is None
        assert event["next_state"] == "VALIDATED"
        assert event["reason_code"] == "WORKFLOW_VALIDATED"
        assert event["outcome"] == "RECORDED"
        assert event["step_id"] is None
        assert event["attempt_id"] is None


def test_creation_audit_restart(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

    with connect_database(path) as db:
        after = list_audit_events(db, wid, OWNER)

        assert before == after
        assert len(after) == 2


def test_creation_audit_failure_rolls_back(base_workflow):
    path, wid = base_workflow

    tables = (
        "workflows",
        "workflow_revisions",
        "workflow_steps",
        "step_dependencies",
        "audit_events",
    )

    with connect_database(path) as db:
        plan = load_plan(db, wid, OWNER)

        before = {
            table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in tables
        }

        db.execute(
            """
            CREATE TEMP TRIGGER reject_creation_audit
            BEFORE INSERT ON audit_events
            BEGIN
                SELECT RAISE(ABORT, 'Synthetic audit failure');
            END
            """
        )

        with pytest.raises(sqlite3.IntegrityError):
            create_workflow(db, OWNER, plan)

        after = {
            table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in tables
        }

        assert before == after
        assert not db.in_transaction


def test_creation_audit_isolated_by_workflow(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        plan = load_plan(db, wid, OWNER)

        before = list_audit_events(db, wid, OWNER)
        second = create_workflow(db, OWNER, plan)

        first_events = list_audit_events(db, wid, OWNER)
        second_events = list_audit_events(db, second, OWNER)

        assert wid != second
        assert first_events == before
        assert len(first_events) == 2
        assert len(second_events) == 1

        assert all(event["workflow_id"] == wid for event in first_events)
        assert second_events[0]["workflow_id"] == second

        assert first_events[0]["event_id"] != second_events[0]["event_id"]
