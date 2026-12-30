"""Atomically replace the current assisted plan while retaining its durable history."""

import sqlite3

from govbridge.adapters.contracts import OperationRequest
from govbridge.planning.graph import DependencyPlan
from govbridge.planning.travel_policy import validate_travel_plan

from .database import transaction
from .integrity import verify_graph
from .repository import _insert_revision, get_workflow, utc_now
from .states import WorkflowState, validate_workflow_transition
from .transitions import (
    AuthorizationRequired,
    _update_workflow_state,
    require_current_revision,
)


def supersede_revision(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    expected_revision: int,
    plan: DependencyPlan,
    *,
    expected_completed: tuple[str, ...] | None = None,
) -> int:
    with transaction(db):
        workflow = get_workflow(db, workflow_id, owner_id)
        require_current_revision(db, workflow_id, expected_revision)
        current = WorkflowState(workflow["state"])
        if current not in {
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
            WorkflowState.EXECUTING,
            WorkflowState.AWAITING_USER,
        }:
            raise AuthorizationRequired("Workflow cannot accept a replacement plan")

        previous = verify_graph(db, workflow_id, owner_id, expected_revision)
        steps = db.execute(
            "SELECT step_id, state FROM workflow_steps WHERE workflow_id = ? AND revision = ?",
            (workflow_id, expected_revision),
        ).fetchall()
        if any(
            step["state"] in {"RUNNING", "RECONCILIATION_REQUIRED"} for step in steps
        ):
            raise AuthorizationRequired("An earlier step requires reconciliation")
        completed = {step["step_id"] for step in steps if step["state"] == "COMPLETED"}
        if expected_completed is not None and set(expected_completed) != completed:
            raise AuthorizationRequired("The reviewed completion snapshot has changed")

        validate_travel_plan(plan)
        if previous == plan:
            raise ValueError("The replacement plan is unchanged")

        # A changed step ID or revision must never make an earlier effect retryable.
        operations = [
            step.operation for step in plan.steps if step.operation is not None
        ]
        attempts = db.execute(
            """
            SELECT e.state, e.outcome_code, s.operation_json, h.attempt_id
            FROM execution_attempts AS e
            JOIN workflow_steps AS s USING (workflow_id, revision, step_id)
            LEFT JOIN execution_evidence AS h ON h.attempt_id = e.id
            WHERE e.workflow_id = ?
            """,
            (workflow_id,),
        )
        for attempt in attempts:
            if (
                attempt["state"] != "AWAITING_USER"
                or attempt["outcome_code"] != "HANDOFF_PREPARED"
                or attempt["attempt_id"] is None
            ):
                raise AuthorizationRequired(
                    "An earlier attempt requires reconciliation"
                )
            earlier = OperationRequest.model_validate_json(attempt["operation_json"])
            if any(
                proposed.provider == earlier.provider
                and proposed.operation == earlier.operation
                and (
                    proposed.operator is None
                    or earlier.operator is None
                    or proposed.operator == earlier.operator
                )
                for proposed in operations
            ):
                raise AuthorizationRequired("An earlier handoff would be repeated")

        validate_workflow_transition(current, WorkflowState.REPLANNING)
        _update_workflow_state(
            db,
            workflow_id,
            owner_id,
            expected_revision,
            current,
            WorkflowState.REPLANNING,
        )
        revision = expected_revision + 1
        _insert_revision(
            db,
            workflow_id,
            revision,
            plan,
            utc_now(),
            provider_state="AWAITING_APPROVAL",
        )
        _update_workflow_state(
            db,
            workflow_id,
            owner_id,
            revision,
            WorkflowState.REPLANNING,
            WorkflowState.VALIDATED,
        )
        _update_workflow_state(
            db,
            workflow_id,
            owner_id,
            revision,
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
        )
        return revision
