import pytest

from govbridge.persistence import approval, authorization, consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
)
from govbridge.persistence.authorization import evaluate_authorization
from govbridge.persistence.consent import ConsentScope, grant_consent
from govbridge.persistence.database import connect_database
from govbridge.persistence.integrity import verify_graph
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowIntegrityError,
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

STEP = "ksrtc_search_routes"
OWNER = "owner1"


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

    with connect_database(tmp_path / "security.db") as db:
        migrate(db)

        plan = coordinate(intent).plan
        wid = create_workflow(db, OWNER, plan)

        prepare(db, wid)

        preview = preview_action(db, wid, OWNER, STEP)

        aid = grant_approval(
            db,
            wid,
            OWNER,
            STEP,
            preview["action_hash"],
            60,
        )

        yield db, wid, aid


def prepare(db, wid):
    transition_step(
        db,
        wid,
        OWNER,
        STEP,
        StepState.PENDING,
        StepState.AWAITING_APPROVAL,
    )


def evaluate(workflow):
    db, wid, aid = workflow

    return evaluate_authorization(db, wid, OWNER, STEP, aid)


def test_cross_workflow_approval_replay(workflow):
    db, wid, aid = workflow

    plan = verify_graph(db, wid, OWNER)
    other = create_workflow(db, OWNER, plan)

    prepare(db, other)

    with pytest.raises(AuthorizationRequired):
        evaluate_authorization(db, other, OWNER, STEP, aid)


def test_cross_workflow_fingerprint_replay(workflow):
    db, wid, _ = workflow

    original = preview_action(db, wid, OWNER, STEP)

    plan = verify_graph(db, wid, OWNER)
    other = create_workflow(db, OWNER, plan)

    prepare(db, other)

    with pytest.raises(AuthorizationRequired):
        grant_approval(
            db,
            other,
            OWNER,
            STEP,
            original["action_hash"],
            60,
        )


def test_consent_cannot_replace_approval(workflow):
    db, wid, _ = workflow

    scope = ConsentScope(
        issuer="digilocker",
        recipient="govbridge",
        purpose="document_review",
        fields=("document_type",),
    )

    cid = grant_consent(db, wid, OWNER, scope, 60)

    with pytest.raises(AuthorizationRequired):
        evaluate_authorization(db, wid, OWNER, STEP, cid)


def test_capability_disabled_after_approval(workflow, monkeypatch):
    original = approval.capabilities

    def disabled(provider, operation):
        result = original(provider, operation)

        return result.model_copy(
            update={
                "mode": "UNAVAILABLE",
                "url": None,
            }
        )

    monkeypatch.setattr(approval, "capabilities", disabled)

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


def test_handoff_changed_after_approval(workflow, monkeypatch):
    original = approval.capabilities

    def changed(provider, operation):
        result = original(provider, operation)

        return result.model_copy(update={"url": "https://example.invalid/"})

    monkeypatch.setattr(approval, "capabilities", changed)

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


def test_data_sharing_denied(workflow, monkeypatch):
    original = authorization.describe_action

    def changed(*args, **kwargs):
        action = original(*args, **kwargs)

        action["data_fields_shared"] = ["document_type"]

        return action

    monkeypatch.setattr(
        authorization,
        "describe_action",
        changed,
    )

    with pytest.raises(
        AuthorizationRequired,
        match="Data-sharing execution is disabled",
    ):
        evaluate(workflow)


def test_operation_key_tampering(workflow):
    db, wid, _ = workflow

    db.execute("DROP TRIGGER immutable_step_contract")

    db.execute(
        "UPDATE workflow_steps "
        "SET operation_key = 'tampered' "
        "WHERE workflow_id = ? AND step_id = ?",
        (wid, STEP),
    )

    with pytest.raises(WorkflowIntegrityError):
        evaluate(workflow)


def test_approval_requirement_tampering(workflow):
    db, wid, _ = workflow

    db.execute("DROP TRIGGER immutable_step_contract")

    db.execute(
        "UPDATE workflow_steps "
        "SET requires_approval = 0 "
        "WHERE workflow_id = ? "
        "AND step_id = 'validate'",
        (wid,),
    )

    # Validation normally requires no approval.
    # Change it to create a contract mismatch.
    db.execute(
        "UPDATE workflow_steps "
        "SET requires_approval = 1 "
        "WHERE workflow_id = ? "
        "AND step_id = 'validate'",
        (wid,),
    )

    with pytest.raises(WorkflowIntegrityError):
        evaluate(workflow)


def test_new_revision_invalidates_old_approval(workflow):
    db, wid, _ = workflow

    db.execute(
        """
        INSERT INTO workflow_revisions
        SELECT workflow_id, 2, plan_json,
               plan_hash, created_at
        FROM workflow_revisions
        WHERE workflow_id = ? AND revision = 1
        """,
        (wid,),
    )

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


@pytest.mark.parametrize(
    "state",
    [
        "PLANNED",
        "COMPLETED",
        "FAILED",
        "REPLANNING",
        "RECONCILIATION_REQUIRED",
    ],
)
def test_inactive_workflow_denied(workflow, state):
    db, wid, _ = workflow

    db.execute(
        "UPDATE workflows SET state = ? WHERE id = ?",
        (state, wid),
    )

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


def test_future_dated_approval_denied(workflow, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 999)

    with pytest.raises(AuthorizationRequired):
        evaluate(workflow)


def test_repeated_evaluation_is_read_only(workflow):
    db, _wid, aid = workflow

    before = db.total_changes

    results = [evaluate(workflow) for _ in range(5)]

    assert all(result == results[0] for result in results)

    assert db.total_changes == before

    row = db.execute(
        "SELECT consumed_at FROM approvals WHERE id = ?",
        (aid,),
    ).fetchone()

    assert row["consumed_at"] is None


def test_eligibility_cannot_enable_execution(workflow):
    db, wid, _ = workflow

    assert evaluate(workflow).eligible is True

    transition_workflow(
        db,
        wid,
        OWNER,
        WorkflowState.VALIDATED,
        WorkflowState.AWAITING_APPROVAL,
    )

    with pytest.raises(AuthorizationRequired):
        transition_workflow(
            db,
            wid,
            OWNER,
            WorkflowState.AWAITING_APPROVAL,
            WorkflowState.EXECUTING,
        )


def test_eligibility_cannot_bypass_step_gate(workflow):
    db, wid, _ = workflow

    assert evaluate(workflow).eligible is True

    with pytest.raises(AuthorizationRequired):
        transition_step(
            db,
            wid,
            OWNER,
            STEP,
            StepState.AWAITING_APPROVAL,
            StepState.READY,
        )
