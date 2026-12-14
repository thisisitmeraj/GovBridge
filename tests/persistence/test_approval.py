import pytest

from govbridge.persistence import consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
    require_approval,
    revoke_approval,
)
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowNotFound,
    create_workflow,
)
from govbridge.persistence.transitions import AuthorizationRequired
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints

STEP = "ksrtc_search_routes"


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

    intent = CitizenIntent(
        goal="Compare Bengaluru to Ooty travel",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-15",
            travel="both",
        ),
    )

    with connect_database(tmp_path / "test.db") as db:
        migrate(db)

        wid = create_workflow(db, "owner1", coordinate(intent).plan)

        yield db, wid


def approve(db, wid, step=STEP):
    preview = preview_action(db, wid, "owner1", step)

    return grant_approval(
        db,
        wid,
        "owner1",
        step,
        preview["action_hash"],
        60,
    )


def test_preview(workflow):
    db, wid = workflow

    preview = preview_action(db, wid, "owner1", STEP)
    action = preview["action"]

    assert action["capability"]["mode"] == "ASSISTED"
    assert action["provider_cost_minor"] is None
    assert action["data_fields_shared"] == []
    assert len(preview["action_hash"]) == 64


def test_stable_fingerprint(workflow):
    db, wid = workflow

    assert preview_action(db, wid, "owner1", STEP) == preview_action(
        db, wid, "owner1", STEP
    )


def test_grant_and_verify(workflow):
    db, wid = workflow

    aid = approve(db, wid)

    require_approval(db, aid, wid, "owner1", STEP)


def test_wrong_fingerprint(workflow):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired):
        grant_approval(db, wid, "owner1", STEP, "a" * 64, 60)


def test_changed_step_denied(workflow):
    db, wid = workflow

    aid = approve(db, wid)

    with pytest.raises(AuthorizationRequired):
        require_approval(db, aid, wid, "owner1", "irctc_search_routes")


def test_cross_owner_preview(workflow):
    db, wid = workflow

    with pytest.raises(WorkflowNotFound):
        preview_action(db, wid, "owner2", STEP)


def test_cross_owner_grant(workflow):
    db, wid = workflow

    preview = preview_action(db, wid, "owner1", STEP)

    with pytest.raises(WorkflowNotFound):
        grant_approval(
            db,
            wid,
            "owner2",
            STEP,
            preview["action_hash"],
            60,
        )


def test_cross_owner_verification(workflow):
    db, wid = workflow

    aid = approve(db, wid)

    with pytest.raises(WorkflowNotFound):
        require_approval(db, aid, wid, "owner2", STEP)


def test_cross_owner_revocation(workflow):
    db, wid = workflow

    aid = approve(db, wid)

    with pytest.raises(WorkflowNotFound):
        revoke_approval(db, aid, wid, "owner2")


def test_expiry(workflow, monkeypatch):
    db, wid = workflow

    aid = approve(db, wid)

    monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

    with pytest.raises(AuthorizationRequired):
        require_approval(db, aid, wid, "owner1", STEP)


def test_revocation(workflow):
    db, wid = workflow

    aid = approve(db, wid)

    revoke_approval(db, aid, wid, "owner1")

    with pytest.raises(AuthorizationRequired):
        require_approval(db, aid, wid, "owner1", STEP)


def test_consumed_approval_denied(workflow):
    db, wid = workflow

    aid = approve(db, wid)

    db.execute(
        "UPDATE approvals SET consumed_at = 1001 WHERE id = ?",
        (aid,),
    )

    with pytest.raises(AuthorizationRequired):
        require_approval(db, aid, wid, "owner1", STEP)


@pytest.mark.parametrize(
    "duration",
    [0, -1, 901, True, 1.5, "60"],
)
def test_invalid_duration(workflow, duration):
    db, wid = workflow

    preview = preview_action(db, wid, "owner1", STEP)

    with pytest.raises(ValueError):
        grant_approval(
            db,
            wid,
            "owner1",
            STEP,
            preview["action_hash"],
            duration,
        )


@pytest.mark.parametrize("step", ["validate", "review"])
def test_unsupported_step(workflow, step):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired):
        preview_action(db, wid, "owner1", step)


def test_missing_approval(workflow):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired):
        require_approval(db, "missing", wid, "owner1", STEP)


def test_wrong_revision(workflow):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired):
        preview_action(db, wid, "owner1", STEP, revision=2)


def test_cancelled_workflow(workflow):
    db, wid = workflow

    aid = approve(db, wid)

    db.execute(
        "UPDATE workflows SET state = 'CANCELLED' WHERE id = ?",
        (wid,),
    )

    with pytest.raises(AuthorizationRequired):
        require_approval(db, aid, wid, "owner1", STEP)


def test_approval_does_not_grant_consent(workflow):
    db, wid = workflow

    approve(db, wid)

    assert db.execute("SELECT COUNT(*) FROM consents").fetchone()[0] == 0


def test_approval_does_not_start_execution(workflow):
    db, wid = workflow

    approve(db, wid)

    row = db.execute(
        "SELECT state FROM workflow_steps WHERE workflow_id = ? AND step_id = ?",
        (wid, STEP),
    ).fetchone()

    assert row["state"] == "PENDING"
