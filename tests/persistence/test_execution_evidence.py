import sqlite3

import pytest
import test_dispatch

from govbridge.persistence import executor
from govbridge.persistence.repository import WorkflowNotFound

dispatch_claimed = test_dispatch.claimed


@pytest.fixture(name="claimed")
def fixture_claimed(request):
    return request.getfixturevalue("dispatch_claimed")


def execute(claimed):
    db, wid, aid = claimed

    return executor.execute_claimed_operation(db, wid, "owner1", aid)


def evidence(claimed):
    db, wid, aid = claimed

    return executor.get_execution_evidence(db, wid, "owner1", aid)


def test_evidence_persisted(claimed):
    result = execute(claimed)
    stored = evidence(claimed)

    assert stored["handoff_url"] == result.handoff_url
    assert stored["provenance"] == "LOCAL_CAPABILITY_REGISTRY"
    assert stored["external_completion_verified"] == 0


def test_wrong_owner(claimed):
    execute(claimed)

    db, wid, aid = claimed

    with pytest.raises(WorkflowNotFound):
        executor.get_execution_evidence(db, wid, "other_owner", aid)


def test_no_evidence_before_dispatch(claimed):
    with pytest.raises(WorkflowNotFound):
        evidence(claimed)


def test_failure_has_no_evidence(claimed, monkeypatch):
    monkeypatch.setattr(
        executor,
        "execute_operation",
        lambda _: {},
    )

    result = execute(claimed)

    assert result.state == "RECONCILIATION_REQUIRED"

    with pytest.raises(WorkflowNotFound):
        evidence(claimed)


def test_evidence_update_denied(claimed):
    execute(claimed)

    db, _, aid = claimed

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE execution_evidence SET handoff_url = ? WHERE attempt_id = ?",
            ("https://example.com", aid),
        )


def test_evidence_delete_denied(claimed):
    execute(claimed)

    db, _, aid = claimed

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "DELETE FROM execution_evidence WHERE attempt_id = ?",
            (aid,),
        )


def test_evidence_replace_denied(claimed):
    execute(claimed)

    db, _, aid = claimed

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            INSERT OR REPLACE INTO execution_evidence
            SELECT * FROM execution_evidence
            WHERE attempt_id = ?
            """,
            (aid,),
        )


def test_outcome_immutable(claimed):
    execute(claimed)

    db, _, aid = claimed

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE execution_attempts SET outcome_code = 'OTHER' WHERE id = ?",
            (aid,),
        )


def test_evidence_failure_rolls_back(claimed):
    db, wid, aid = claimed

    db.execute(
        """
        CREATE TEMP TRIGGER evidence_failure
        BEFORE INSERT ON execution_evidence
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic failure');
        END;
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        execute(claimed)

    attempt = db.execute(
        "SELECT state, outcome_code FROM execution_attempts WHERE id = ?",
        (aid,),
    ).fetchone()

    step = db.execute(
        "SELECT state FROM workflow_steps "
        "WHERE workflow_id = ? "
        "AND step_id = 'ksrtc_search_routes'",
        (wid,),
    ).fetchone()

    assert attempt["state"] == "DISPATCHING"
    assert attempt["outcome_code"] is None
    assert step["state"] == "RUNNING"

    with pytest.raises(WorkflowNotFound):
        evidence(claimed)
