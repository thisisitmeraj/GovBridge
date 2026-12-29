import pytest

from govbridge.persistence import consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
)
from govbridge.persistence.claims import (
    DuplicateClaim,
    claim_operation,
)
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import create_workflow
from govbridge.persistence.states import StepState, WorkflowState
from govbridge.persistence.transitions import (
    transition_step,
    transition_workflow,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints

OWNER = "owner1"
STEP = "ksrtc_search_routes"


def prepare_workflow(db):
    intent = CitizenIntent(
        goal="Travel from Bengaluru to Ooty",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-15",
            travel="both",
        ),
    )

    wid = create_workflow(db, OWNER, coordinate(intent).plan)

    transition_workflow(
        db,
        wid,
        OWNER,
        WorkflowState.VALIDATED,
        WorkflowState.AWAITING_APPROVAL,
    )

    transition_step(
        db,
        wid,
        OWNER,
        STEP,
        StepState.PENDING,
        StepState.AWAITING_APPROVAL,
    )

    return wid


def approve(db, wid):
    preview = preview_action(db, wid, OWNER, STEP)

    return grant_approval(
        db,
        wid,
        OWNER,
        STEP,
        preview["action_hash"],
        60,
    )


def claim(db, wid, aid):
    return claim_operation(db, wid, OWNER, STEP, aid)


@pytest.fixture
def path(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

    return tmp_path / "test.db"


def test_second_approval_cannot_duplicate_claim(path):
    with connect_database(path) as db:
        migrate(db)

        wid = prepare_workflow(db)

        first = approve(db, wid)
        second = approve(db, wid)

        assert first != second

        claim(db, wid, first)

        with pytest.raises(DuplicateClaim):
            claim(db, wid, second)

        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1

        assert (
            db.execute(
                "SELECT consumed_at FROM approvals WHERE id = ?",
                (second,),
            ).fetchone()[0]
            is None
        )


def test_claim_survives_database_reopen(path):
    with connect_database(path) as db:
        migrate(db)

        wid = prepare_workflow(db)
        aid = approve(db, wid)

        result = claim(db, wid, aid)

    with connect_database(path) as db:
        with pytest.raises(DuplicateClaim):
            claim(db, wid, aid)

        row = db.execute("SELECT * FROM execution_attempts").fetchone()

        assert row["id"] == result.attempt_id
        assert row["operation_key"] == result.operation_key
        assert row["state"] == "CLAIMED"


def test_repeated_replay_has_only_audit_effect(path):
    with connect_database(path) as db:
        migrate(db)

        wid = prepare_workflow(db)
        aid = approve(db, wid)

        claim(db, wid, aid)

        tables = (
            "workflows",
            "workflow_revisions",
            "workflow_steps",
            "step_dependencies",
            "consents",
            "approvals",
            "execution_attempts",
            "execution_evidence",
            "handoff_acknowledgements",
            "validation_results",
            "citizen_reviews",
        )

        def snapshot():
            return {
                table: [
                    tuple(row)
                    for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")
                ]
                for table in tables
            }

        before = snapshot()
        changes = db.total_changes

        audit_before = [
            dict(row)
            for row in db.execute("SELECT * FROM audit_events ORDER BY sequence")
        ]

        for _ in range(10):
            with pytest.raises(DuplicateClaim):
                claim(db, wid, aid)

        assert snapshot() == before
        assert db.total_changes == changes + 10

        audit_after = [
            dict(row)
            for row in db.execute("SELECT * FROM audit_events ORDER BY sequence")
        ]

        assert audit_after[: len(audit_before)] == audit_before

        new_events = audit_after[len(audit_before) :]

        assert len(new_events) == 10

        for event in new_events:
            assert event["event_type"] == "AUTHORIZATION_DENIED"
            assert event["workflow_id"] == wid
            assert event["revision"] == 1
            assert event["step_id"] == STEP
            assert event["actor_kind"] == "SYSTEM"
            assert event["actor_id"] == "govbridge"
            assert event["outcome"] == "DENIED"
            assert event["reason_code"] == "AUTHORIZATION_REJECTED"
            assert event["approval_id"] is None
            assert event["attempt_id"] is None

        assert not db.in_transaction


def test_independent_workflows_have_distinct_keys(path):
    with connect_database(path) as db:
        migrate(db)

        first_wid = prepare_workflow(db)
        second_wid = prepare_workflow(db)

        first = claim(db, first_wid, approve(db, first_wid))

        second = claim(db, second_wid, approve(db, second_wid))

        assert first.operation_key != second.operation_key
        assert first.attempt_id != second.attempt_id

        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 2


def test_operation_key_stable_before_and_after_claim(path):
    with connect_database(path) as db:
        migrate(db)

        wid = prepare_workflow(db)

        before = db.execute(
            "SELECT operation_key FROM workflow_steps "
            "WHERE workflow_id = ? AND step_id = ?",
            (wid, STEP),
        ).fetchone()[0]

        aid = approve(db, wid)
        result = claim(db, wid, aid)

        assert result.operation_key == before

    with connect_database(path) as db:
        after = db.execute(
            "SELECT operation_key FROM execution_attempts "
            "WHERE workflow_id = ? AND step_id = ?",
            (wid, STEP),
        ).fetchone()[0]

        assert after == before
