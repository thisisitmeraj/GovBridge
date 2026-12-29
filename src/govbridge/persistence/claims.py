import sqlite3
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from . import consent
from .audit_integration import record_event
from .authorization import check_authorization
from .denial_audit import authorization_transaction
from .repository import get_workflow, utc_now
from .states import (
    StepState,
    WorkflowState,
    validate_step_transition,
    validate_workflow_transition,
)
from .transitions import AuthorizationRequired, StaleState


class DuplicateClaim(AuthorizationRequired):
    pass


class ClaimResult(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    attempt_id: str
    workflow_id: str
    revision: int
    step_id: str
    approval_id: str
    operation_key: str
    action_hash: str
    claimed_at: int

    state: Literal["CLAIMED"] = "CLAIMED"
    dispatched: Literal[False] = False


def claim_operation(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    approval_id: str,
    revision: int = 1,
) -> ClaimResult:
    with authorization_transaction(
        db,
        workflow_id,
        owner_id,
        revision,
        step_id=step_id,
    ):
        workflow = get_workflow(db, workflow_id, owner_id)

        workflow_state = WorkflowState(workflow["state"])

        consent.check_context(db, workflow_id, owner_id, revision)

        if workflow_state not in {
            WorkflowState.AWAITING_APPROVAL,
            WorkflowState.EXECUTING,
        }:
            raise AuthorizationRequired("Workflow cannot accept execution claims")

        existing = db.execute(
            """
            SELECT id
            FROM execution_attempts
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
            """,
            (workflow_id, revision, step_id),
        ).fetchone()

        if existing is not None:
            raise DuplicateClaim("Operation already claimed")

        authorization = check_authorization(
            db,
            workflow_id,
            owner_id,
            step_id,
            approval_id,
            revision,
        )

        row = db.execute(
            """
            SELECT state
            FROM workflow_steps
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
            """,
            (workflow_id, revision, step_id),
        ).fetchone()

        current = StepState(row["state"])

        now = consent.current_epoch()
        timestamp = utc_now()
        attempt_id = uuid4().hex

        consumed = db.execute(
            """
            UPDATE approvals
            SET consumed_at = ?
            WHERE id = ?
              AND workflow_id = ?
              AND revision = ?
              AND step_id = ?
              AND actor_id = ?
              AND action_hash = ?
              AND granted_at <= ?
              AND expires_at > ?
              AND revoked_at IS NULL
              AND consumed_at IS NULL
            """,
            (
                now,
                approval_id,
                workflow_id,
                revision,
                step_id,
                owner_id,
                authorization.action_hash,
                now,
                now,
            ),
        )

        if consumed.rowcount != 1:
            raise AuthorizationRequired("Approval cannot be consumed")

        if workflow_state == WorkflowState.AWAITING_APPROVAL:
            validate_workflow_transition(
                workflow_state,
                WorkflowState.EXECUTING,
            )

            updated = db.execute(
                """
                UPDATE workflows
                SET state = ?, updated_at = ?
                WHERE id = ?
                  AND owner_id = ?
                  AND state = ?
                """,
                (
                    WorkflowState.EXECUTING,
                    timestamp,
                    workflow_id,
                    owner_id,
                    workflow_state,
                ),
            )

            if updated.rowcount != 1:
                raise StaleState("Workflow state has changed")

        targets = (
            (StepState.READY, StepState.RUNNING)
            if current == StepState.AWAITING_APPROVAL
            else (StepState.RUNNING,)
        )

        for target in targets:
            validate_step_transition(current, target)

            updated = db.execute(
                """
                UPDATE workflow_steps
                SET state = ?, updated_at = ?
                WHERE workflow_id = ?
                  AND revision = ?
                  AND step_id = ?
                  AND state = ?
                """,
                (
                    target,
                    timestamp,
                    workflow_id,
                    revision,
                    step_id,
                    current,
                ),
            )

            if updated.rowcount != 1:
                raise StaleState("Step state has changed")

            current = target

        db.execute(
            """
            INSERT INTO execution_attempts (
                id, workflow_id, revision, step_id,
                actor_id, operation_key, approval_id,
                action_hash, attempt_number, state,
                claimed_at, updated_at,
                outcome_code, reconciliation_ref
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?,
                1, 'CLAIMED', ?, ?, NULL, NULL
            )
            """,
            (
                attempt_id,
                workflow_id,
                revision,
                step_id,
                owner_id,
                authorization.operation_key,
                approval_id,
                authorization.action_hash,
                now,
                now,
            ),
        )

        record_event(
            db,
            workflow_id,
            owner_id,
            "OPERATION_CLAIMED",
            revision=revision,
            step_id=step_id,
            attempt_id=attempt_id,
            next_state="CLAIMED",
            mode="ASSISTED",
        )

        return ClaimResult(
            attempt_id=attempt_id,
            workflow_id=workflow_id,
            revision=revision,
            step_id=step_id,
            approval_id=approval_id,
            operation_key=authorization.operation_key,
            action_hash=authorization.action_hash,
            claimed_at=now,
        )
