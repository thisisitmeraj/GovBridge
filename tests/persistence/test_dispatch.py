import pytest

from govbridge.persistence import consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
)
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.dispatch import begin_dispatch
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowNotFound,
    create_workflow,
)
from govbridge.persistence.states import StepState, WorkflowState
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    transition_step,
    transition_workflow,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints

OWNER = "owner1"
STEP = "ksrtc_search_routes"


@pytest.fixture
def claimed(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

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

    with connect_database(tmp_path / "test.db") as db:
        migrate(db)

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

        preview = preview_action(db, wid, OWNER, STEP)

        aid = grant_approval(
            db,
            wid,
            OWNER,
            STEP,
            preview["action_hash"],
            60,
        )

        claim = claim_operation(db, wid, OWNER, STEP, aid)

        yield db, wid, claim.attempt_id


def dispatch(claimed):
    db, wid, attempt_id = claimed

    return begin_dispatch(db, wid, OWNER, attempt_id)


def state(claimed):
    db, _, attempt_id = claimed

    return db.execute(
        "SELECT state FROM execution_attempts WHERE id = ?",
        (attempt_id,),
    ).fetchone()[0]


def test_valid_dispatch(claimed):
    result = dispatch(claimed)

    assert result.state == "DISPATCHING"
    assert result.provider_invoked is False
    assert result.operation.provider == "ksrtc"
    assert result.operation.operation == "search_routes"
    assert state(claimed) == "DISPATCHING"


def test_duplicate_dispatch(claimed):
    dispatch(claimed)

    with pytest.raises(AuthorizationRequired):
        dispatch(claimed)

    assert state(claimed) == "DISPATCHING"


def test_wrong_owner(claimed):
    db, wid, attempt_id = claimed

    with pytest.raises(WorkflowNotFound):
        begin_dispatch(db, wid, "other_owner", attempt_id)

    assert state(claimed) == "CLAIMED"


def test_unknown_attempt(claimed):
    db, wid, _ = claimed

    with pytest.raises(WorkflowNotFound):
        begin_dispatch(db, wid, OWNER, "unknown")

    assert state(claimed) == "CLAIMED"


@pytest.mark.parametrize("now", [1060, 1100])
def test_expired_approval(claimed, monkeypatch, now):
    monkeypatch.setattr(consent, "current_epoch", lambda: now)

    with pytest.raises(AuthorizationRequired):
        dispatch(claimed)

    assert state(claimed) == "CLAIMED"


def test_clock_before_claim(claimed, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 999)

    with pytest.raises(AuthorizationRequired):
        dispatch(claimed)

    assert state(claimed) == "CLAIMED"


def test_wrong_revision(claimed):
    db, wid, attempt_id = claimed

    with pytest.raises(AuthorizationRequired):
        begin_dispatch(db, wid, OWNER, attempt_id, revision=2)

    assert state(claimed) == "CLAIMED"


def test_inactive_workflow(claimed):
    db, wid, _ = claimed

    db.execute(
        "UPDATE workflows SET state = 'FAILED' WHERE id = ?",
        (wid,),
    )

    with pytest.raises(AuthorizationRequired):
        dispatch(claimed)

    assert state(claimed) == "CLAIMED"


def test_step_not_running(claimed):
    db, wid, _ = claimed

    db.execute(
        "UPDATE workflow_steps SET state = 'FAILED' "
        "WHERE workflow_id = ? AND step_id = ?",
        (wid, STEP),
    )

    with pytest.raises(AuthorizationRequired):
        dispatch(claimed)

    assert state(claimed) == "CLAIMED"


def test_changed_capability(claimed, monkeypatch):
    from govbridge.persistence import dispatch as module

    original = module.capabilities

    def changed(provider, operation):
        return original(provider, operation).model_copy(update={"mode": "UNAVAILABLE"})

    monkeypatch.setattr(module, "capabilities", changed)

    with pytest.raises(AuthorizationRequired):
        dispatch(claimed)

    assert state(claimed) == "CLAIMED"


def test_dispatch_preserves_approval(claimed):
    db, _, _ = claimed

    before = dict(db.execute("SELECT * FROM approvals").fetchone())

    dispatch(claimed)

    after = dict(db.execute("SELECT * FROM approvals").fetchone())

    assert before == after


def test_dispatch_preserves_step_state(claimed):
    db, wid, _ = claimed

    dispatch(claimed)

    row = db.execute(
        "SELECT state FROM workflow_steps WHERE workflow_id = ? AND step_id = ?",
        (wid, STEP),
    ).fetchone()

    assert row[0] == "RUNNING"
