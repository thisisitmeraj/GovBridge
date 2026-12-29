from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import test_concurrent_claims as fixtures
import test_internal_validation as validation

from govbridge.capabilities import Capability
from govbridge.persistence import internal_validation
from govbridge.persistence.database import connect_database
from govbridge.persistence.repository import (
    create_workflow,
    load_plan,
)
from govbridge.persistence.states import WorkflowState
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    transition_workflow,
)
from govbridge.planning.graph import DependencyPlan

OWNER = "owner1"

base_workflow = fixtures.workflow


def test_capability_change(base_workflow, monkeypatch):
    path, wid = base_workflow

    with connect_database(path) as db:
        validation.prepare_handoffs((db, wid))

        def unavailable(provider, operation):
            return Capability(
                provider=provider,
                operation=operation,
                mode="UNAVAILABLE",
            )

        monkeypatch.setattr(
            internal_validation,
            "capabilities",
            unavailable,
        )

        with pytest.raises(AuthorizationRequired):
            validation.validate((db, wid))

        assert validation.validation_state((db, wid)) == "PENDING"


def test_downstream_provider_bypass(base_workflow):
    path, original = base_workflow

    with connect_database(path) as db:
        plan = load_plan(db, original, OWNER)

        steps = []

        for step in plan.steps:
            if step.id == "validate":
                step = step.model_copy(
                    update={"dependencies": ("ksrtc_search_routes",)}
                )

            elif step.id == "tnstc_setc_search_routes":
                step = step.model_copy(update={"dependencies": ("validate",)})

            elif step.id == "review":
                step = step.model_copy(
                    update={
                        "dependencies": (
                            "validate",
                            "tnstc_setc_search_routes",
                            "irctc_search_routes",
                            "tn_epass_check_requirement",
                        )
                    }
                )

            steps.append(step)

        modified = DependencyPlan(
            intent=plan.intent,
            steps=tuple(steps),
        )

        wid = create_workflow(db, OWNER, modified)

        transition_workflow(
            db,
            wid,
            OWNER,
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
        )

        step_id = "ksrtc_search_routes"

        fixtures.prepare_step(db, wid, step_id)

        approval = fixtures.approve(db, wid, step_id)

        claim = validation.claim_operation(db, wid, OWNER, step_id, approval)

        validation.executor.execute_claimed_operation(db, wid, OWNER, claim.attempt_id)

        validation.acknowledge_handoff(
            db,
            wid,
            OWNER,
            claim.attempt_id,
            claim.action_hash,
        )

        with pytest.raises(
            AuthorizationRequired,
            match="downstream operations",
        ):
            validation.validate((db, wid))

        assert validation.validation_state((db, wid)) == "PENDING"


@pytest.mark.parametrize("workers", [2, 3])
def test_concurrent_validation(base_workflow, workers):
    path, wid = base_workflow

    with connect_database(path) as db:
        validation.prepare_handoffs((db, wid))

    barrier = Barrier(workers)

    def worker(_):
        with connect_database(path) as db:
            barrier.wait(timeout=15)

            try:
                validation.validate((db, wid))
                return "COMPLETED"

            except AuthorizationRequired:
                return "DENIED"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(worker, range(workers)))

    assert results.count("COMPLETED") == 1
    assert results.count("DENIED") == workers - 1

    with connect_database(path) as db:
        count = db.execute(
            "SELECT COUNT(*) FROM validation_results WHERE workflow_id = ?",
            (wid,),
        ).fetchone()[0]

        assert count == 1

        assert validation.validation_state((db, wid)) == "COMPLETED"

    print(f"Workers: {workers}, outcomes: {results}")
