import pytest
import test_authorization as fixtures
import test_dispatch as dispatch_fixtures

from govbridge.persistence import consent
from govbridge.persistence.approval import revoke_approval
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.authorization import evaluate_authorization
from govbridge.persistence.denial_audit import authorization_transaction
from govbridge.persistence.dispatch import begin_dispatch
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = "owner1"
STEP = fixtures.STEP

workflow = fixtures.workflow
claimed = dispatch_fixtures.claimed


def events(db, wid):
    return list_audit_events(db, wid, OWNER, limit=100)


def assert_denial(db, wid, before, step=STEP):
    after = events(db, wid)

    assert after[:-1] == before

    event = after[-1]

    assert event["event_type"] == "AUTHORIZATION_DENIED"
    assert event["workflow_id"] == wid
    assert event["revision"] == 1
    assert event["step_id"] == step
    assert event["actor_kind"] == "SYSTEM"
    assert event["actor_id"] == "govbridge"
    assert event["outcome"] == "DENIED"
    assert event["reason_code"] == "AUTHORIZATION_REJECTED"
    assert event["approval_id"] is None
    assert event["attempt_id"] is None
    assert event["consent_id"] is None
    assert not db.in_transaction


def test_missing_approval_denial(workflow):
    db, wid, _ = workflow
    before = events(db, wid)

    with pytest.raises(AuthorizationRequired):
        evaluate_authorization(db, wid, OWNER, STEP, "missing")

    assert_denial(db, wid, before)


def test_expired_approval_denial(workflow, monkeypatch):
    db, wid, aid = workflow
    before = events(db, wid)

    monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

    with pytest.raises(AuthorizationRequired):
        evaluate_authorization(db, wid, OWNER, STEP, aid)

    assert_denial(db, wid, before)
    assert events(db, wid)[-1]["occurred_at"] == 1060


def test_revoked_approval_denial(workflow):
    db, wid, aid = workflow

    revoke_approval(db, aid, wid, OWNER)
    before = events(db, wid)

    with pytest.raises(AuthorizationRequired):
        evaluate_authorization(db, wid, OWNER, STEP, aid)

    assert_denial(db, wid, before)


def test_cross_owner_no_event(workflow):
    db, wid, aid = workflow
    before = events(db, wid)

    with pytest.raises(WorkflowNotFound):
        evaluate_authorization(db, wid, "owner2", STEP, aid)

    assert events(db, wid) == before


def test_unknown_workflow_no_event(workflow):
    db, _wid, aid = workflow
    before = db.total_changes

    with pytest.raises(WorkflowNotFound):
        evaluate_authorization(db, "unknown", OWNER, STEP, aid)

    assert db.total_changes == before


def test_wrong_revision_no_event(workflow):
    db, wid, aid = workflow
    before = events(db, wid)

    with pytest.raises(AuthorizationRequired):
        evaluate_authorization(db, wid, OWNER, STEP, aid, revision=2)

    assert events(db, wid) == before


def test_success_has_no_denial(workflow):
    db, wid, aid = workflow
    before = events(db, wid)

    result = evaluate_authorization(db, wid, OWNER, STEP, aid)

    assert result.eligible
    assert events(db, wid) == before


def test_rollback_before_denial(workflow):
    db, wid, _ = workflow
    before = events(db, wid)

    with (
        pytest.raises(AuthorizationRequired),
        authorization_transaction(db, wid, OWNER, 1, step_id=STEP),
    ):
        db.execute(
            "UPDATE workflows SET state = 'CANCELLED' WHERE id = ?",
            (wid,),
        )

        raise AuthorizationRequired("Synthetic rejection")

    state = db.execute(
        "SELECT state FROM workflows WHERE id = ?",
        (wid,),
    ).fetchone()[0]

    assert state == "VALIDATED"
    assert_denial(db, wid, before)


def test_audit_failure_preserves_denial(workflow):
    db, wid, _ = workflow
    before = events(db, wid)

    db.execute(
        """
        CREATE TEMP TRIGGER reject_denial_audit
        BEFORE INSERT ON audit_events
        WHEN NEW.event_type = 'AUTHORIZATION_DENIED'
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic audit failure');
        END
        """
    )

    with pytest.raises(AuthorizationRequired) as error:
        evaluate_authorization(db, wid, OWNER, STEP, "missing")

    assert "Authorization denial audit unavailable" in (error.value.__notes__)

    assert events(db, wid) == before
    assert not db.in_transaction


def test_dispatch_expiry_denial(claimed, monkeypatch):
    db, wid, attempt_id = claimed
    before = events(db, wid)

    monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

    with pytest.raises(AuthorizationRequired):
        begin_dispatch(db, wid, OWNER, attempt_id)

    assert_denial(db, wid, before)

    state = db.execute(
        "SELECT state FROM execution_attempts WHERE id = ?",
        (attempt_id,),
    ).fetchone()[0]

    assert state == "CLAIMED"


def test_sensitive_error_redacted(workflow):
    db, wid, _ = workflow
    before = events(db, wid)

    secret = "synthetic-private-information"

    with (
        pytest.raises(AuthorizationRequired),
        authorization_transaction(db, wid, OWNER, 1, step_id=STEP),
    ):
        raise AuthorizationRequired(secret)

    assert_denial(db, wid, before)
    assert secret not in str(events(db, wid)[-1])
