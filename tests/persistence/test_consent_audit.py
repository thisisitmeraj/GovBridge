import sqlite3

import pytest
import test_consent as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.audit_integration import record_event
from govbridge.persistence.consent import (
    grant_consent,
    require_consent,
    revoke_consent,
)
from govbridge.persistence.database import transaction
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = "owner1"

workflow = fixtures.workflow
scope = fixtures.scope


def test_grant_audit(workflow, scope):
    db, wid = workflow
    before = list_audit_events(db, wid, OWNER)

    cid = grant_consent(db, wid, OWNER, scope, 60)

    events = list_audit_events(db, wid, OWNER)

    assert events[:-1] == before

    event = events[-1]

    assert event["event_type"] == "CONSENT_GRANTED"
    assert event["consent_id"] == cid
    assert event["approval_id"] is None
    assert event["actor_id"] == OWNER
    assert event["actor_kind"] == "CITIZEN"
    assert event["revision"] == 1
    assert event["reason_code"] == "CONSENT_RECORDED"
    assert event["outcome"] == "RECORDED"


def test_revocation_audit(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)
    before = list_audit_events(db, wid, OWNER)

    revoke_consent(db, cid, wid, OWNER)

    events = list_audit_events(db, wid, OWNER)

    assert events[:-1] == before
    assert events[-1]["event_type"] == "CONSENT_REVOKED"
    assert events[-1]["consent_id"] == cid
    assert events[-1]["reason_code"] == "CONSENT_WITHDRAWN"
    assert events[-1]["actor_id"] == OWNER

    with pytest.raises(AuthorizationRequired):
        require_consent(db, cid, wid, OWNER, scope)


def test_cross_owner_grant(workflow, scope):
    db, wid = workflow
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(WorkflowNotFound):
        grant_consent(db, wid, "other_owner", scope, 60)

    assert list_audit_events(db, wid, OWNER) == before


def test_cross_owner_revocation(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(WorkflowNotFound):
        revoke_consent(db, cid, wid, "other_owner")

    assert list_audit_events(db, wid, OWNER) == before

    require_consent(db, cid, wid, OWNER, scope)


def test_repeated_revocation(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)
    revoke_consent(db, cid, wid, OWNER)

    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(AuthorizationRequired):
        revoke_consent(db, cid, wid, OWNER)

    assert list_audit_events(db, wid, OWNER) == before


def test_duplicate_grant_event(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "CONSENT_GRANTED",
            consent_id=cid,
        )

    assert list_audit_events(db, wid, OWNER) == before


def test_missing_consent_reference(workflow):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "CONSENT_GRANTED",
        )


def test_unknown_consent_reference(workflow):
    db, wid = workflow

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "CONSENT_GRANTED",
            consent_id="a" * 32,
        )


def test_false_revocation_event(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "CONSENT_REVOKED",
            consent_id=cid,
        )

    assert list_audit_events(db, wid, OWNER) == before


def reject_audit(db):
    db.execute(
        """
        CREATE TEMP TRIGGER reject_consent_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type IN (
            'CONSENT_GRANTED',
            'CONSENT_REVOKED'
        )
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )


def test_grant_rollback(workflow, scope):
    db, wid = workflow

    before = list_audit_events(db, wid, OWNER)
    count = db.execute("SELECT COUNT(*) FROM consents").fetchone()[0]

    reject_audit(db)

    with pytest.raises(sqlite3.IntegrityError):
        grant_consent(db, wid, OWNER, scope, 60)

    assert db.execute("SELECT COUNT(*) FROM consents").fetchone()[0] == count

    assert list_audit_events(db, wid, OWNER) == before
    assert not db.in_transaction


def test_revocation_rollback(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)
    before = list_audit_events(db, wid, OWNER)

    reject_audit(db)

    with pytest.raises(sqlite3.IntegrityError):
        revoke_consent(db, cid, wid, OWNER)

    require_consent(db, cid, wid, OWNER, scope)

    assert list_audit_events(db, wid, OWNER) == before
    assert not db.in_transaction


def test_audit_payload_minimization(workflow, scope):
    db, wid = workflow

    grant_consent(db, wid, OWNER, scope, 60)

    event = list_audit_events(db, wid, OWNER)[-1]

    forbidden = {
        "fields_json",
        "issuer",
        "recipient",
        "purpose",
        "document_content",
        "api_key",
        "raw_prompt",
    }

    assert forbidden.isdisjoint(event)
    assert "document_type" not in str(event)


def test_cross_workflow_reference(workflow, scope):
    from govbridge.persistence.repository import (
        create_workflow,
        load_plan,
    )

    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)

    second = create_workflow(db, OWNER, load_plan(db, wid, OWNER))

    before = list_audit_events(db, second, OWNER)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            second,
            OWNER,
            "CONSENT_GRANTED",
            consent_id=cid,
        )

    assert list_audit_events(db, second, OWNER) == before


def test_wrong_revision_reference(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(sqlite3.IntegrityError), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "CONSENT_GRANTED",
            revision=2,
            consent_id=cid,
        )

    assert list_audit_events(db, wid, OWNER) == before


def test_unrelated_event_reference(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)
    before = list_audit_events(db, wid, OWNER)

    with pytest.raises(AuthorizationRequired), transaction(db):
        record_event(
            db,
            wid,
            OWNER,
            "WORKFLOW_CREATED",
            next_state="VALIDATED",
            consent_id=cid,
        )

    assert list_audit_events(db, wid, OWNER) == before


def test_timestamp_consistency(workflow, scope, monkeypatch):
    from govbridge.persistence import consent

    db, wid = workflow

    cid = grant_consent(db, wid, OWNER, scope, 60)

    granted = list_audit_events(db, wid, OWNER)[-1]

    assert granted["occurred_at"] == 1000

    monkeypatch.setattr(consent, "current_epoch", lambda: 1030)

    revoke_consent(db, cid, wid, OWNER)

    revoked = list_audit_events(db, wid, OWNER)[-1]

    assert revoked["occurred_at"] == 1030

    row = db.execute(
        """
        SELECT granted_at, revoked_at
        FROM consents WHERE id = ?
        """,
        (cid,),
    ).fetchone()

    assert row["granted_at"] == granted["occurred_at"]
    assert row["revoked_at"] == revoked["occurred_at"]
