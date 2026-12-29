import sqlite3
from enum import StrEnum

from . import consent
from .database import transaction
from .execution_lock import (
    ExecutionLockBusy,
    database_identity,
    execution_lock,
)
from .repository import WorkflowNotFound, get_workflow
from .transitions import AuthorizationRequired


class RecoveryStatus(StrEnum):
    CLAIMED = "CLAIMED"
    ACTIVE = "ACTIVE"
    INTERRUPTED = "INTERRUPTED"
    PRESERVED = "PRESERVED"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"


def get_attempt(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
    revision: int,
) -> sqlite3.Row:
    get_workflow(db, workflow_id, owner_id)

    row = db.execute(
        """
        SELECT *
        FROM execution_attempts
        WHERE id = ?
          AND workflow_id = ?
          AND actor_id = ?
          AND revision = ?
        """,
        (
            attempt_id,
            workflow_id,
            owner_id,
            revision,
        ),
    ).fetchone()

    if row is None:
        raise WorkflowNotFound("Attempt not found")

    return row


def detect_interruption(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
    revision: int = 1,
) -> RecoveryStatus:
    consent.check_context(db, workflow_id, owner_id, revision)

    get_attempt(db, workflow_id, owner_id, attempt_id, revision)

    try:
        with execution_lock(database_identity(db), attempt_id), transaction(db):
            consent.check_context(db, workflow_id, owner_id, revision)

            attempt = get_attempt(
                db,
                workflow_id,
                owner_id,
                attempt_id,
                revision,
            )

            if attempt["state"] == "DISPATCHING":
                return RecoveryStatus.INTERRUPTED

            if attempt["state"] == "CLAIMED":
                return RecoveryStatus.CLAIMED

            return RecoveryStatus.PRESERVED

    except ExecutionLockBusy:
        return RecoveryStatus.ACTIVE


def recover_interrupted_dispatch(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
    revision: int = 1,
) -> RecoveryStatus:
    from .dispatch import DispatchResult
    from .executor import _persist_outcome
    from .integrity import verify_graph

    consent.check_context(db, workflow_id, owner_id, revision)

    get_attempt(db, workflow_id, owner_id, attempt_id, revision)

    try:
        with execution_lock(database_identity(db), attempt_id):
            consent.check_context(db, workflow_id, owner_id, revision)

            attempt = get_attempt(db, workflow_id, owner_id, attempt_id, revision)

            if attempt["state"] == "CLAIMED":
                return RecoveryStatus.CLAIMED

            if attempt["state"] != "DISPATCHING":
                return RecoveryStatus.PRESERVED

            plan = verify_graph(db, workflow_id, owner_id, revision)

            step = next(item for item in plan.steps if item.id == attempt["step_id"])

            if (
                step.kind != "provider"
                or step.operation is None
                or not step.requires_approval
            ):
                raise AuthorizationRequired("Invalid recovery operation")

            dispatch = DispatchResult(
                attempt_id=attempt_id,
                workflow_id=workflow_id,
                revision=revision,
                step_id=step.id,
                operation=step.operation,
                action_hash=attempt["action_hash"],
            )

            _persist_outcome(
                db,
                owner_id,
                dispatch,
                handoff_url=None,
            )

            return RecoveryStatus.RECONCILIATION_REQUIRED

    except ExecutionLockBusy:
        return RecoveryStatus.ACTIVE
