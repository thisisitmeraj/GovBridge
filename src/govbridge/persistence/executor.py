import json
import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict

from govbridge.adapters.registry import execute_operation
from govbridge.capabilities import capabilities

from . import consent
from .attempts import AttemptState, validate_attempt_transition
from .audit_integration import record_event
from .database import transaction
from .dispatch import DispatchResult, _begin_dispatch
from .execution_lock import ExecutionLockBusy, database_identity, execution_lock
from .execution_result import validate_provider_result
from .repository import (
    WorkflowNotFound,
    get_workflow,
    sha256,
    utc_now,
)
from .states import StepState, validate_step_transition
from .transitions import AuthorizationRequired, StaleState


class ExecutionResult(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    attempt_id: str
    workflow_id: str
    step_id: str

    state: Literal[
        "AWAITING_USER",
        "RECONCILIATION_REQUIRED",
    ]

    outcome_code: str
    handoff_url: str | None = None
    external_completion_verified: Literal[False] = False


def _persist_outcome(
    db: sqlite3.Connection,
    owner_id: str,
    dispatch: DispatchResult,
    *,
    handoff_url: str | None,
) -> ExecutionResult:
    success = handoff_url is not None

    target = (
        AttemptState.AWAITING_USER if success else AttemptState.RECONCILIATION_REQUIRED
    )

    step_target = (
        StepState.AWAITING_USER if success else StepState.RECONCILIATION_REQUIRED
    )

    outcome = "HANDOFF_PREPARED" if success else "ADAPTER_OUTCOME_UNKNOWN"

    with transaction(db):
        get_workflow(db, dispatch.workflow_id, owner_id)
        if not success:
            consent.check_context(db, dispatch.workflow_id, owner_id, dispatch.revision)
            approval = db.execute(
                """
                SELECT a.action_json, a.action_hash, a.plan_hash
                FROM execution_attempts AS e
                JOIN approvals AS a ON a.id = e.approval_id
                WHERE e.id = ? AND e.workflow_id = ? AND e.revision = ?
                  AND e.step_id = ? AND e.actor_id = ?
                  AND e.action_hash = ? AND e.state = 'DISPATCHING'
                  AND a.workflow_id = e.workflow_id AND a.revision = e.revision
                  AND a.step_id = e.step_id AND a.actor_id = e.actor_id
                  AND a.granted_at <= e.claimed_at
                  AND a.consumed_at = e.claimed_at
                  AND a.expires_at > e.claimed_at
                """,
                (
                    dispatch.attempt_id,
                    dispatch.workflow_id,
                    dispatch.revision,
                    dispatch.step_id,
                    owner_id,
                    dispatch.action_hash,
                ),
            ).fetchone()
            plan_hash = db.execute(
                "SELECT plan_hash FROM workflow_revisions WHERE workflow_id = ? AND revision = ?",
                (dispatch.workflow_id, dispatch.revision),
            ).fetchone()
            if (
                not approval
                or not plan_hash
                or approval["plan_hash"] != plan_hash[0]
                or approval["action_hash"] != dispatch.action_hash
                or sha256(approval["action_json"]) != dispatch.action_hash
            ):
                raise AuthorizationRequired(
                    "Historical dispatch approval integrity failure"
                )
            action = json.loads(approval["action_json"])
            if (
                action["actor_id"] != owner_id
                or action["revision"] != dispatch.revision
                or action["step_id"] != dispatch.step_id
                or action["operation"] != dispatch.operation.model_dump(mode="json")
                or action["capability"]["mode"] != "ASSISTED"
            ):
                raise AuthorizationRequired("Historical dispatch action mismatch")

        if success:
            approved = db.execute(
                """
                SELECT a.action_json
                FROM execution_attempts AS e
                JOIN approvals AS a
                  ON a.id = e.approval_id
                WHERE e.id = ?
                  AND e.workflow_id = ?
                  AND e.revision = ?
                  AND e.step_id = ?
                  AND e.actor_id = ?
                  AND e.action_hash = ?
                  AND e.state = 'DISPATCHING'
                """,
                (
                    dispatch.attempt_id,
                    dispatch.workflow_id,
                    dispatch.revision,
                    dispatch.step_id,
                    owner_id,
                    dispatch.action_hash,
                ),
            ).fetchone()

            if approved is None:
                raise AuthorizationRequired("Approved execution not found")

            payload = approved["action_json"]

            if sha256(payload) != dispatch.action_hash:
                raise AuthorizationRequired("Approved action integrity failure")

            action = json.loads(payload)

            current = capabilities(
                dispatch.operation.provider,
                dispatch.operation.operation,
            )

            if (
                current.mode != "ASSISTED"
                or action["operation"] != dispatch.operation.model_dump(mode="json")
                or action["capability"] != current.model_dump(mode="json")
                or handoff_url != current.url
                or action["data_fields_shared"] != []
            ):
                raise AuthorizationRequired("Handoff differs from approved action")

        validate_attempt_transition(
            AttemptState.DISPATCHING,
            target,
        )

        validate_step_transition(
            StepState.RUNNING,
            step_target,
        )

        now = consent.current_epoch()

        updated = db.execute(
            """
            UPDATE execution_attempts
            SET state = ?,
                outcome_code = ?,
                updated_at = MAX(updated_at, ?)
            WHERE id = ?
              AND workflow_id = ?
              AND revision = ?
              AND step_id = ?
              AND actor_id = ?
              AND action_hash = ?
              AND state = 'DISPATCHING'
            """,
            (
                target,
                outcome,
                now,
                dispatch.attempt_id,
                dispatch.workflow_id,
                dispatch.revision,
                dispatch.step_id,
                owner_id,
                dispatch.action_hash,
            ),
        )

        if updated.rowcount != 1:
            raise StaleState("Execution attempt has changed")

        updated = db.execute(
            """
            UPDATE workflow_steps
            SET state = ?, updated_at = ?
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
              AND state = 'RUNNING'
            """,
            (
                step_target,
                utc_now(),
                dispatch.workflow_id,
                dispatch.revision,
                dispatch.step_id,
            ),
        )

        if updated.rowcount != 1:
            raise StaleState("Execution step has changed")

        if success:
            db.execute(
                """
                INSERT INTO execution_evidence (
                    attempt_id,
                    handoff_url,
                    provenance,
                    external_completion_verified,
                    recorded_at
                )
                SELECT id, ?,
                    'LOCAL_CAPABILITY_REGISTRY',
                    0, updated_at
                FROM execution_attempts
                WHERE id = ?
                """,
                (
                    handoff_url,
                    dispatch.attempt_id,
                ),
            )

        record_event(
            db,
            dispatch.workflow_id,
            owner_id,
            ("HANDOFF_PREPARED" if success else "RECONCILIATION_REQUIRED"),
            revision=dispatch.revision,
            step_id=dispatch.step_id,
            attempt_id=dispatch.attempt_id,
            previous_state="DISPATCHING",
            next_state=target.value,
            mode="ASSISTED",
        )

    return ExecutionResult(
        attempt_id=dispatch.attempt_id,
        workflow_id=dispatch.workflow_id,
        step_id=dispatch.step_id,
        state=target.value,
        outcome_code=outcome,
        handoff_url=handoff_url,
    )


def _execute_claimed_operation(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
    revision: int = 1,
) -> ExecutionResult:
    dispatch = _begin_dispatch(
        db,
        workflow_id,
        owner_id,
        attempt_id,
        revision,
    )

    try:
        response = execute_operation(dispatch.operation)

        result = validate_provider_result(dispatch, response)

        url = result.capability.url

        if url is None:
            raise ValueError("Missing handoff URL")

    except Exception:  # noqa: BLE001
        return _persist_outcome(
            db,
            owner_id,
            dispatch,
            handoff_url=None,
        )

    try:
        return _persist_outcome(
            db,
            owner_id,
            dispatch,
            handoff_url=url,
        )

    except AuthorizationRequired:
        return _persist_outcome(
            db,
            owner_id,
            dispatch,
            handoff_url=None,
        )


def get_execution_evidence(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
) -> dict:
    get_workflow(db, workflow_id, owner_id)

    row = db.execute(
        """
        SELECT evidence.*
        FROM execution_evidence AS evidence
        JOIN execution_attempts AS attempt
          ON attempt.id = evidence.attempt_id
        WHERE attempt.id = ?
          AND attempt.workflow_id = ?
          AND attempt.actor_id = ?
        """,
        (attempt_id, workflow_id, owner_id),
    ).fetchone()

    if row is None:
        raise WorkflowNotFound("Execution evidence not found")

    return dict(row)


def execute_claimed_operation(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
    revision: int = 1,
) -> ExecutionResult:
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
            return _execute_claimed_operation(
                db, workflow_id, owner_id, attempt_id, revision
            )
    except ExecutionLockBusy as exc:
        raise AuthorizationRequired("Execution attempt is active") from exc
