import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import test_dispatch as dispatch_fixtures
import test_repository as repository_fixtures

from govbridge.persistence import executor, revisions
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
    require_approval,
)
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.integrity import verify_graph
from govbridge.persistence.migration import migrate
from govbridge.persistence.recovery import recover_interrupted_dispatch
from govbridge.persistence.repository import (
    WorkflowNotFound,
    create_workflow,
    load_plan,
)
from govbridge.persistence.states import StepState
from govbridge.persistence.transitions import AuthorizationRequired, transition_step
from govbridge.planning.coordinator import coordinate

db = repository_fixtures.db
plan = repository_fixtures.plan
claimed = dispatch_fixtures.claimed
OWNER = dispatch_fixtures.OWNER
STEP = dispatch_fixtures.STEP


def alternative(plan, travel="rail"):
    constraints = plan.intent.constraints.model_copy(update={"travel": travel})
    return coordinate(plan.intent.model_copy(update={"constraints": constraints})).plan


def test_revision_rebinds_approvals_and_freezes_old_steps(db, plan):
    wid = create_workflow(db, OWNER, plan)
    old_hash = preview_action(db, wid, OWNER, STEP)["action_hash"]
    aid = grant_approval(db, wid, OWNER, STEP, old_hash, 60)
    new = alternative(plan, "bus")
    assert revisions.supersede_revision(db, wid, OWNER, 1, new) == 2
    assert verify_graph(db, wid, OWNER, 2) == new
    assert verify_graph(db, wid, OWNER, 1) == plan
    with pytest.raises(AuthorizationRequired):
        require_approval(db, aid, wid, OWNER, STEP, 2)
    with pytest.raises(AuthorizationRequired):
        transition_step(db, wid, OWNER, STEP, StepState.PENDING, StepState.BLOCKED, 1)
    with pytest.raises(AuthorizationRequired):
        revisions.supersede_revision(db, wid, OWNER, 1, new)
    events = db.execute(
        "SELECT revision, next_state FROM audit_events ORDER BY sequence DESC LIMIT 3"
    )
    assert list(map(tuple, events)) == [
        (2, "AWAITING_APPROVAL"),
        (2, "VALIDATED"),
        (1, "REPLANNING"),
    ]


def test_revision_failure_rolls_back_all_changes(db, plan):
    wid = create_workflow(db, OWNER, plan)
    with pytest.raises(WorkflowNotFound):
        revisions.supersede_revision(db, wid, "other", 1, alternative(plan))
    db.execute("""CREATE TRIGGER fail_revision BEFORE INSERT ON step_dependencies
               WHEN NEW.revision = 2 BEGIN SELECT RAISE(ABORT, 'injected'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        revisions.supersede_revision(db, wid, OWNER, 1, alternative(plan))
    assert db.execute("SELECT state FROM workflows").fetchone()[0] == "VALIDATED"
    assert db.execute("SELECT count(*) FROM workflow_revisions").fetchone()[0] == 1
    assert db.execute("SELECT count(*) FROM audit_events").fetchone()[0] == 1


@pytest.mark.parametrize("stage", ["claimed", "dispatching", "uncertain"])
def test_inflight_or_uncertain_attempt_blocks_replacement(claimed, stage):
    db, wid, attempt_id = claimed
    if stage != "claimed":
        dispatch_fixtures.dispatch(claimed)
    if stage == "uncertain":
        recover_interrupted_dispatch(db, wid, OWNER, attempt_id)
    new = alternative(load_plan(db, wid, OWNER))
    with pytest.raises(AuthorizationRequired):
        revisions.supersede_revision(db, wid, OWNER, 1, new)
    assert db.execute("SELECT count(*) FROM workflow_revisions").fetchone()[0] == 1


def test_prepared_handoff_preserved_and_cannot_be_reintroduced(claimed):
    db, wid, attempt_id = claimed
    executor.execute_claimed_operation(db, wid, OWNER, attempt_id)
    original = load_plan(db, wid, OWNER)
    with pytest.raises(AuthorizationRequired):
        revisions.supersede_revision(db, wid, OWNER, 1, alternative(original, "bus"))
    assert revisions.supersede_revision(db, wid, OWNER, 1, alternative(original)) == 2
    with pytest.raises(AuthorizationRequired):
        revisions.supersede_revision(db, wid, OWNER, 2, original)
    assert (
        db.execute("SELECT attempt_id FROM execution_evidence").fetchone()[0]
        == attempt_id
    )


def test_handoff_operator_omission_cannot_repeat_an_existing_handoff(claimed):
    db, wid, attempt_id = claimed
    executor.execute_claimed_operation(db, wid, OWNER, attempt_id)
    new = alternative(load_plan(db, wid, OWNER), "bus")
    changed = []
    for step in new.steps:
        if step.id == STEP:
            operator = None if step.operation.operator else "KSRTC"
            step = step.model_copy(
                update={
                    "operation": step.operation.model_copy(
                        update={"operator": operator}
                    )
                }
            )
        changed.append(step)
    with pytest.raises(AuthorizationRequired):
        revisions.supersede_revision(
            db, wid, OWNER, 1, new.model_copy(update={"steps": tuple(changed)})
        )


def test_fresh_approval_and_claim(db, plan):
    wid = create_workflow(db, OWNER, plan)
    old_hash = preview_action(db, wid, OWNER, STEP)["action_hash"]
    old_grant = grant_approval(db, wid, OWNER, STEP, old_hash, 60)
    revisions.supersede_revision(db, wid, OWNER, 1, alternative(plan, "bus"))
    with pytest.raises(AuthorizationRequired):
        claim_operation(db, wid, OWNER, STEP, old_grant, 1)
    with pytest.raises(AuthorizationRequired):
        claim_operation(db, wid, OWNER, STEP, old_grant, 2)
    new_hash = preview_action(db, wid, OWNER, STEP, 2)["action_hash"]
    assert new_hash != old_hash
    grant = grant_approval(db, wid, OWNER, STEP, new_hash, 60, 2)
    assert claim_operation(db, wid, OWNER, STEP, grant, 2).revision == 2


def test_concurrent_replacements_commit_exactly_one(tmp_path, plan):
    path = tmp_path / "concurrent.db"
    with connect_database(path) as db:
        migrate(db)
        wid = create_workflow(db, OWNER, plan)
    barrier = Barrier(2)

    def replace(travel):
        new = alternative(plan, travel)
        with connect_database(path) as db:
            barrier.wait(timeout=10)
            try:
                return revisions.supersede_revision(db, wid, OWNER, 1, new)
            except AuthorizationRequired:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert set(pool.map(replace, ["bus", "rail"])) == {None, 2}
    with connect_database(path) as db:
        assert verify_graph(db, wid, OWNER, 1) == plan
        assert verify_graph(db, wid, OWNER, 2) in [
            alternative(plan, "bus"),
            alternative(plan),
        ]


def test_changed_completion_snapshot_is_rejected(db, plan):
    wid = create_workflow(db, OWNER, plan)
    with pytest.raises(AuthorizationRequired):
        revisions.supersede_revision(
            db, wid, OWNER, 1, alternative(plan), expected_completed=(STEP,)
        )
    assert db.execute("SELECT count(*) FROM workflow_revisions").fetchone()[0] == 1
