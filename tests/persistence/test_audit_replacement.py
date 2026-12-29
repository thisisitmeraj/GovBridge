import sqlite3
from uuid import uuid4

import pytest
import test_approval_audit as approval_tests
import test_consent_audit as consent_tests

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.consent import grant_consent

OWNER = "owner1"

approval_workflow = approval_tests.workflow
consent_workflow = consent_tests.workflow
scope = consent_tests.scope


def replace_event(db, event):
    data = {key: value for key, value in event.items() if key != "sequence"}

    data["event_id"] = uuid4().hex

    columns = ", ".join(data)
    placeholders = ", ".join("?" for _ in data)

    db.execute(
        f"INSERT OR REPLACE INTO audit_events ({columns}) VALUES ({placeholders})",
        tuple(data.values()),
    )


@pytest.mark.parametrize("recursive", [0, 1])
def test_approval_replacement(approval_workflow, recursive):
    db, wid = approval_workflow

    approval_tests.approve(db, wid)

    before = list_audit_events(db, wid, OWNER)
    event = before[-1]

    assert event["event_type"] == "APPROVAL_GRANTED"

    db.execute(f"PRAGMA recursive_triggers = {recursive}")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Audit logical event already exists",
    ):
        replace_event(db, event)

    assert list_audit_events(db, wid, OWNER) == before


@pytest.mark.parametrize("recursive", [0, 1])
def test_consent_replacement(consent_workflow, scope, recursive):
    db, wid = consent_workflow

    grant_consent(db, wid, OWNER, scope, 60)

    before = list_audit_events(db, wid, OWNER)
    event = before[-1]

    assert event["event_type"] == "CONSENT_GRANTED"

    db.execute(f"PRAGMA recursive_triggers = {recursive}")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Audit logical event already exists",
    ):
        replace_event(db, event)

    assert list_audit_events(db, wid, OWNER) == before


def test_approval_replacement_without_new_guard(
    approval_workflow,
):
    db, wid = approval_workflow

    approval_tests.approve(db, wid)

    before = list_audit_events(db, wid, OWNER)
    event = before[-1]

    db.execute("PRAGMA recursive_triggers = OFF")
    db.execute("DROP TRIGGER prevent_audit_logical_replacement")

    replace_event(db, event)

    after = list_audit_events(db, wid, OWNER)

    assert len(after) == len(before)
    assert after[:-1] == before[:-1]
    assert after[-1]["event_id"] != event["event_id"]


def test_recursive_triggers_defence(approval_workflow):
    db, wid = approval_workflow

    approval_tests.approve(db, wid)

    before = list_audit_events(db, wid, OWNER)

    db.execute("PRAGMA recursive_triggers = ON")
    db.execute("DROP TRIGGER prevent_audit_logical_replacement")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Audit deletion disabled",
    ):
        replace_event(db, before[-1])

    assert list_audit_events(db, wid, OWNER) == before
