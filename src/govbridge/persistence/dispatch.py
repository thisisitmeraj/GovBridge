import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict

from govbridge.adapters.contracts import OperationRequest
from govbridge.capabilities import capabilities

from . import consent
from .attempts import AttemptState, validate_attempt_transition
from .audit_integration import record_event
from .denial_audit import authorization_transaction
from .execution_lock import ExecutionLockBusy, database_identity, execution_lock
from .integrity import verify_graph
from .repository import (
    WorkflowNotFound,
    canonical_json,
    get_workflow,
    sha256,
)
from .transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
    StaleState,
)


class DispatchResult(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    attempt_id: str
    workflow_id: str
    revision: int
    step_id: str
    operation: OperationRequest
    action_hash: str
    state: Literal["DISPATCHING"] = "DISPATCHING"
    provider_invoked: Literal[False] = False


def _begin_dispatch(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
    revision: int = 1,
) -> DispatchResult:
    with authorization_transaction(
        db,
        workflow_id,
        owner_id,
        revision,
        attempt_id=attempt_id,
    ):
        consent.check_context(db, workflow_id, owner_id, revision)

        workflow = get_workflow(db, workflow_id, owner_id)

        if workflow["state"] != "EXECUTING":
            raise AuthorizationRequired("Workflow is not executing")

        attempt = db.execute(
            """
            SELECT * FROM execution_attempts
            WHERE id = ?
              AND workflow_id = ?
              AND revision = ?
              AND actor_id = ?
            """,
            (
                attempt_id,
                workflow_id,
                revision,
                owner_id,
            ),
        ).fetchone()

        if attempt is None:
            raise WorkflowNotFound("Attempt not found")

        if attempt["state"] != "CLAIMED":
            raise AuthorizationRequired("Attempt is not dispatchable")

        plan = verify_graph(db, workflow_id, owner_id, revision)

        step_id = attempt["step_id"]

        step = next(item for item in plan.steps if item.id == step_id)

        if (
            step.kind != "provider"
            or step.operation is None
            or not step.requires_approval
        ):
            raise AuthorizationRequired("Unsupported dispatch operation")

        rows = db.execute(
            """
            SELECT step_id, state, operation_key
            FROM workflow_steps
            WHERE workflow_id = ?
              AND revision = ?
            """,
            (workflow_id, revision),
        ).fetchall()

        steps = {row["step_id"]: row for row in rows}

        if steps[step_id]["state"] != "RUNNING":
            raise AuthorizationRequired("Step is not running")

        for dependency in step.dependencies:
            if steps[dependency]["state"] != "COMPLETED":
                raise DependencyIncomplete("Step dependencies are incomplete")

        capability = capabilities(
            step.operation.provider,
            step.operation.operation,
        )

        if capability.mode != "ASSISTED":
            raise AuthorizationRequired("Unsupported dispatch mode")

        plan_hash = db.execute(
            """
            SELECT plan_hash FROM workflow_revisions
            WHERE workflow_id = ? AND revision = ?
            """,
            (workflow_id, revision),
        ).fetchone()[0]

        operation_key = steps[step_id]["operation_key"]

        if attempt["operation_key"] != operation_key:
            raise AuthorizationRequired("Operation identity has changed")

        action = {
            "contract_version": 1,
            "actor_id": owner_id,
            "workflow_id": workflow_id,
            "revision": revision,
            "step_id": step_id,
            "plan_hash": plan_hash,
            "operation_key": operation_key,
            "operation": step.operation.model_dump(mode="json"),
            "capability": capability.model_dump(mode="json"),
            "parameters": plan.intent.constraints.model_dump(mode="json"),
            "data_fields_shared": [],
            "currency": "INR",
            "govbridge_charge_minor": 0,
            "provider_cost_minor": None,
            "consequence": (
                "Prepare an official website handoff only. "
                "No booking, payment, submission or data transfer."
            ),
        }

        payload = canonical_json(action)
        action_hash = sha256(payload)

        if attempt["action_hash"] != action_hash:
            raise AuthorizationRequired("Approved action has changed")

        now = consent.current_epoch()

        approval = db.execute(
            """
            SELECT id FROM approvals
            WHERE id = ?
              AND workflow_id = ?
              AND revision = ?
              AND step_id = ?
              AND actor_id = ?
              AND plan_hash = ?
              AND action_hash = ?
              AND action_json = ?
              AND granted_at <= consumed_at
              AND consumed_at = ?
              AND consumed_at <= ?
              AND expires_at > ?
              AND revoked_at IS NULL
            """,
            (
                attempt["approval_id"],
                workflow_id,
                revision,
                step_id,
                owner_id,
                plan_hash,
                action_hash,
                payload,
                attempt["claimed_at"],
                now,
                now,
            ),
        ).fetchone()

        if approval is None:
            raise AuthorizationRequired("Dispatch approval is invalid or expired")

        validate_attempt_transition(
            AttemptState.CLAIMED,
            AttemptState.DISPATCHING,
        )

        updated = db.execute(
            """
            UPDATE execution_attempts
            SET state = 'DISPATCHING',
                updated_at = ?
            WHERE id = ?
              AND state = 'CLAIMED'
            """,
            (now, attempt_id),
        )

        if updated.rowcount != 1:
            raise StaleState("Attempt state has changed")

        record_event(
            db,
            workflow_id,
            owner_id,
            "DISPATCH_STARTED",
            revision=revision,
            step_id=step_id,
            attempt_id=attempt_id,
            previous_state="CLAIMED",
            next_state="DISPATCHING",
            mode="ASSISTED",
        )

        return DispatchResult(
            attempt_id=attempt_id,
            workflow_id=workflow_id,
            revision=revision,
            step_id=step_id,
            operation=step.operation,
            action_hash=action_hash,
        )


def begin_dispatch(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
    revision: int = 1,
) -> DispatchResult:
    get_workflow(db, workflow_id, owner_id)

    row = db.execute(
        "SELECT id FROM execution_attempts "
        "WHERE id = ? AND workflow_id = ? AND actor_id = ?",
        (attempt_id, workflow_id, owner_id),
    ).fetchone()

    if row is None:
        raise WorkflowNotFound("Attempt not found")

    try:
        with execution_lock(database_identity(db), attempt_id):
            return _begin_dispatch(db, workflow_id, owner_id, attempt_id, revision)
    except ExecutionLockBusy as exc:
        raise AuthorizationRequired("Execution attempt is active") from exc
