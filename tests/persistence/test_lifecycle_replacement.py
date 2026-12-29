import sqlite3

import pytest
import test_acknowledgement_audit as ack_tests
import test_audit_replacement as replacement
import test_finalization_audit as final_tests
import test_outcome_audit as outcome_tests
import test_review_audit as review_tests

from govbridge.persistence import executor
from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.database import connect_database
from govbridge.persistence.dispatch import begin_dispatch

OWNER = "owner1"

claimed = outcome_tests.claimed

base_claimed = ack_tests.base_claimed
fixture_handoff = ack_tests.fixture_handoff

base_workflow = final_tests.base_workflow
reviewable = final_tests.reviewable


def assert_protected(db, wid, event_type, recursive):
    before = list_audit_events(db, wid, OWNER, limit=100)

    matching = [event for event in before if event["event_type"] == event_type]

    assert matching

    db.execute(f"PRAGMA recursive_triggers = {recursive}")

    assert db.execute("PRAGMA recursive_triggers").fetchone()[0] == recursive

    for event in matching:
        with pytest.raises(
            sqlite3.IntegrityError,
            match="Audit logical event already exists",
        ):
            replacement.replace_event(db, event)

        assert list_audit_events(db, wid, OWNER, limit=100) == before

    assert not db.in_transaction


@pytest.mark.parametrize("recursive", [0, 1])
def test_claim_replacement(claimed, recursive):
    db, wid, _ = claimed

    assert_protected(db, wid, "OPERATION_CLAIMED", recursive)


@pytest.mark.parametrize("recursive", [0, 1])
def test_dispatch_replacement(claimed, recursive):
    db, wid, attempt_id = claimed

    begin_dispatch(db, wid, OWNER, attempt_id)

    assert_protected(db, wid, "DISPATCH_STARTED", recursive)


@pytest.mark.parametrize("recursive", [0, 1])
def test_handoff_replacement(claimed, recursive):
    db, wid, _ = claimed

    outcome_tests.execute(claimed)

    assert_protected(db, wid, "HANDOFF_PREPARED", recursive)


@pytest.mark.parametrize("recursive", [0, 1])
def test_reconciliation_replacement(claimed, recursive, monkeypatch):
    db, wid, _ = claimed

    def fail(_):
        raise RuntimeError("Synthetic adapter failure")

    monkeypatch.setattr(executor, "execute_operation", fail)

    result = outcome_tests.execute(claimed)

    assert result.state == "RECONCILIATION_REQUIRED"

    assert_protected(db, wid, "RECONCILIATION_REQUIRED", recursive)


@pytest.mark.parametrize("recursive", [0, 1])
def test_acknowledgement_replacement(handoff, recursive):
    db, wid, _, _ = handoff

    ack_tests.fixtures.acknowledge(handoff)

    assert_protected(db, wid, "HANDOFF_ACKNOWLEDGED", recursive)


@pytest.mark.parametrize("recursive", [0, 1])
def test_validation_replacement(reviewable, recursive):
    path, wid = reviewable

    with connect_database(path) as db:
        assert_protected(db, wid, "VALIDATION_COMPLETED", recursive)


@pytest.mark.parametrize("recursive", [0, 1])
def test_review_replacement(reviewable, recursive):
    path, wid = reviewable

    with connect_database(path) as db:
        review_tests.fixtures.confirm(db, wid)

        assert_protected(db, wid, "REVIEW_CONFIRMED", recursive)


@pytest.mark.parametrize("recursive", [0, 1])
def test_finalization_replacement(reviewable, recursive):
    path, wid = reviewable

    with connect_database(path) as db:
        final_tests.confirm(db, wid)
        final_tests.finalize(db, wid)

        assert_protected(db, wid, "WORKFLOW_FINALIZED", recursive)
