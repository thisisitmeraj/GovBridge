import pytest
import test_denial_audit as fixtures

from govbridge.persistence import denial_audit
from govbridge.persistence.denial_audit import authorization_transaction
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)

OWNER = fixtures.OWNER
STEP = fixtures.STEP

workflow = fixtures.workflow


@pytest.mark.parametrize(
    "failure",
    [RuntimeError, ValueError, TypeError, AuthorizationRequired],
)
def test_secondary_failure_preserves_denial(workflow, monkeypatch, failure):
    db, wid, _ = workflow
    before = fixtures.events(db, wid)

    def fail(*args, **kwargs):
        raise failure("Synthetic private audit failure")

    monkeypatch.setattr(denial_audit, "record_event", fail)

    original = AuthorizationRequired("Original rejection")

    with (
        pytest.raises(AuthorizationRequired) as error,
        authorization_transaction(db, wid, OWNER, 1, step_id=STEP),
    ):
        db.execute(
            "UPDATE workflows SET state = 'CANCELLED' WHERE id = ?",
            (wid,),
        )
        raise original

    assert error.value is original
    assert str(error.value) == "Original rejection"

    assert "Authorization denial audit unavailable" in (error.value.__notes__)

    assert "Synthetic private audit failure" not in str(error.value.__notes__)

    state = db.execute(
        "SELECT state FROM workflows WHERE id = ?",
        (wid,),
    ).fetchone()[0]

    assert state == "VALIDATED"
    assert fixtures.events(db, wid) == before
    assert not db.in_transaction


def test_dependency_failure_preserved(workflow, monkeypatch):
    db, wid, _ = workflow

    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic audit failure")

    monkeypatch.setattr(denial_audit, "record_event", fail)

    original = DependencyIncomplete("Dependency missing")

    with (
        pytest.raises(DependencyIncomplete) as error,
        authorization_transaction(db, wid, OWNER, 1, step_id=STEP),
    ):
        raise original

    assert error.value is original
    assert not db.in_transaction


def test_unexpected_business_failure_not_suppressed(workflow):
    db, wid, _ = workflow
    before = fixtures.events(db, wid)

    with (
        pytest.raises(RuntimeError, match="Business failure"),
        authorization_transaction(db, wid, OWNER, 1, step_id=STEP),
    ):
        raise RuntimeError("Business failure")

    assert fixtures.events(db, wid) == before
    assert not db.in_transaction


def test_success_does_not_invoke_denial_logger(workflow, monkeypatch):
    db, wid, _ = workflow
    before = fixtures.events(db, wid)

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected denial audit invocation")

    monkeypatch.setattr(denial_audit, "record_denial", forbidden)

    with authorization_transaction(db, wid, OWNER, 1, step_id=STEP):
        db.execute("SELECT 1")

    assert fixtures.events(db, wid) == before
    assert not db.in_transaction


def test_nested_transaction_rejected(workflow):
    db, wid, _ = workflow

    db.execute("BEGIN IMMEDIATE")

    try:
        with (
            pytest.raises(
                RuntimeError,
                match="Independent transaction required",
            ),
            authorization_transaction(db, wid, OWNER, 1, step_id=STEP),
        ):
            pytest.fail("Nested transaction accepted")

        assert db.in_transaction

    finally:
        db.rollback()
