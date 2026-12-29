import sqlite3

import pytest
import test_approval as fixtures

from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
    require_approval,
    revoke_approval,
)
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.database import transaction
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = "owner1"
STEP = fixtures.STEP
workflow = fixtures.workflow
approve = fixtures.approve


def test_grant_audit(workflow):
    db, wid = workflow
    before = list_audit_events(db, wid, OWNER)

    aid = approve(db, wid)

    events = list_audit_events(db, wid, OWNER)
    event = events[-1]

    assert events[:-1] == before
    assert event["event_type"] == "APPROVAL_GRANTED"
    assert event["approval_id"] == aid
    assert event["consent_id"] is None
    assert event["step_id"] == STEP
    assert event["revision"] == 1
    assert event["actor_id"] == OWNER
    assert event["actor_kind"] == "CITIZEN"
    assert event["occurred_at"] == 1000


def test_revocation_audit(workflow):
    db, wid = workflow
    aid = approve(db, wid)

    revoke_approval(db, aid, wid, OWNER)

    event = list_audit_events(db, wid, OWNER)[-1]

    assert event["event_type"] == "APPROVAL_REVOKED"
    assert event["approval_id"] == aid
    assert event["step_id"] == STEP
    assert event["reason_code"] == "APPROVAL_WITHDRAWN"

    with pytest.raises(AuthorizationRequired):
        require_approval(db, aid, wid, OWNER, STEP)


def test_wrong_hash_no_event(workflow):
    db, wid = workflow
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(AuthorizationRequired):
        grant_approval(db, wid, OWNER, STEP, "a" * 64, 60)

    assert list_audit_events(db, wid, OWNER) == before


def test_cross_owner_revocation(workflow):
    db, wid = workflow
    aid = approve(db, wid)
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(WorkflowNotFound):
        revoke_approval(db, aid, wid, "owner2")

    assert list_audit_events(db, wid, OWNER) == before
    require_approval(db, aid, wid, OWNER, STEP)


def test_duplicate_revocation(workflow):
    db, wid = workflow
    aid = approve(db, wid)

    revoke_approval(db, aid, wid, OWNER)
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(AuthorizationRequired):
        revoke_approval(db, aid, wid, OWNER)

    assert list_audit_events(db, wid, OWNER) == before


def test_consumed_revocation_denied(workflow):
    db, wid = workflow
    aid = approve(db, wid)

    db.execute(
        "UPDATE approvals SET consumed_at = 1001 WHERE id = ?",
        (aid,),
    )

    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(AuthorizationRequired):
        revoke_approval(db, aid, wid, OWNER)

    assert list_audit_events(db, wid, OWNER) == before


def test_duplicate_grant_event(workflow):
    db, wid = workflow
    aid = approve(db, wid)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "APPROVAL_GRANTED",
            step_id=STEP,
            approval_id=aid,
        )


def test_wrong_step_reference(workflow):
    db, wid = workflow
    aid = approve(db, wid)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "APPROVAL_GRANTED",
            step_id="irctc_search_routes",
            approval_id=aid,
        )


def test_missing_reference(workflow):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "APPROVAL_GRANTED",
            step_id=STEP,
        )


def reject_audit(db):
    db.execute(
        """
        CREATE TEMP TRIGGER reject_approval_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type IN (
            'APPROVAL_GRANTED',
            'APPROVAL_REVOKED'
        )
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )


def test_grant_rollback(workflow):
    db, wid = workflow
    before = list_audit_events(db, wid, OWNER)
    preview = preview_action(db, wid, OWNER, STEP)

    reject_audit(db)

    with pytest.raises(sqlite3.IntegrityError):
        grant_approval(db, wid, OWNER, STEP, preview["action_hash"], 60)

    assert db.execute("SELECT COUNT(*) FROM approvals").fetchone()[0] == 0

    assert list_audit_events(db, wid, OWNER) == before
    assert not db.in_transaction


def test_revocation_rollback(workflow):
    db, wid = workflow
    aid = approve(db, wid)
    before = list_audit_events(db, wid, OWNER)

    reject_audit(db)

    with pytest.raises(sqlite3.IntegrityError):
        revoke_approval(db, aid, wid, OWNER)

    require_approval(db, aid, wid, OWNER, STEP)

    assert list_audit_events(db, wid, OWNER) == before
    assert not db.in_transaction


def test_payload_minimization(workflow):
    db, wid = workflow
    approve(db, wid)

    event = list_audit_events(db, wid, OWNER)[-1]

    assert {
        "action_json",
        "parameters",
        "plan_json",
        "document_content",
        "api_key",
        "raw_prompt",
    }.isdisjoint(event)

    assert "Bengaluru" not in str(event)
    assert "Ooty" not in str(event)


def test_cross_workflow_reference(workflow):
    from govbridge.persistence.repository import (
        create_workflow,
        load_plan,
    )

    db, wid = workflow
    aid = approve(db, wid)

    second = create_workflow(db, OWNER, load_plan(db, wid, OWNER))

    before = list_audit_events(db, second, OWNER)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            second,
            OWNER,
            "APPROVAL_GRANTED",
            step_id=STEP,
            approval_id=aid,
        )

    assert list_audit_events(db, second, OWNER) == before


def test_wrong_revision_reference(workflow):
    db, wid = workflow
    aid = approve(db, wid)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "APPROVAL_GRANTED",
            revision=2,
            step_id=STEP,
            approval_id=aid,
        )


def test_unknown_approval_reference(workflow):
    db, wid = workflow

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "APPROVAL_GRANTED",
            step_id=STEP,
            approval_id="a" * 32,
        )


def test_false_revocation_event(workflow):
    db, wid = workflow
    aid = approve(db, wid)
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "APPROVAL_REVOKED",
            step_id=STEP,
            approval_id=aid,
        )

    assert list_audit_events(db, wid, OWNER) == before


def test_unrelated_event_reference(workflow):
    db, wid = workflow
    aid = approve(db, wid)

    with pytest.raises(AuthorizationRequired), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "WORKFLOW_CREATED",
            next_state="VALIDATED",
            approval_id=aid,
        )


def test_timestamp_consistency(workflow, monkeypatch):
    from govbridge.persistence import consent

    db, wid = workflow
    aid = approve(db, wid)

    granted = list_audit_events(db, wid, OWNER)[-1]

    monkeypatch.setattr(consent, "current_epoch", lambda: 1030)

    revoke_approval(db, aid, wid, OWNER)

    revoked = list_audit_events(db, wid, OWNER)[-1]

    row = db.execute(
        """
        SELECT granted_at, revoked_at
        FROM approvals WHERE id = ?
        """,
        (aid,),
    ).fetchone()

    assert granted["occurred_at"] == row["granted_at"] == 1000
    assert revoked["occurred_at"] == row["revoked_at"] == 1030
