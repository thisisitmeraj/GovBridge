import sqlite3
from uuid import uuid4

from govbridge.capabilities import capabilities
from govbridge.planning.travel_policy import validate_travel_plan

from . import consent
from .audit_integration import record_event
from .database import transaction
from .repository import (
    WorkflowIntegrityError,
    WorkflowNotFound,
    canonical_json,
    load_plan,
    sha256,
)
from .transitions import AuthorizationRequired

MAX_APPROVAL_SECONDS = 900


def describe_action(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    revision: int = 1,
) -> dict:
    consent.check_context(db, workflow_id, owner_id, revision)

    plan = load_plan(db, workflow_id, owner_id, revision)

    validate_travel_plan(plan)

    step = next(
        (item for item in plan.steps if item.id == step_id),
        None,
    )

    if step is None:
        raise WorkflowNotFound("Workflow step not found")

    if step.kind != "provider" or step.operation is None or not step.requires_approval:
        raise AuthorizationRequired("Unsupported approval action")

    row = db.execute(
        """
        SELECT s.*, r.plan_hash
        FROM workflow_steps AS s
        JOIN workflow_revisions AS r
          ON r.workflow_id = s.workflow_id
         AND r.revision = s.revision
        WHERE s.workflow_id = ?
          AND s.revision = ?
          AND s.step_id = ?
        """,
        (workflow_id, revision, step_id),
    ).fetchone()

    if row is None:
        raise WorkflowIntegrityError("Missing persisted step")

    operation = step.operation.model_dump(mode="json")

    expected_key = sha256(f"{workflow_id}:{revision}:{step_id}:{row['plan_hash']}")

    if (
        row["operation_json"] != canonical_json(operation)
        or row["operation_key"] != expected_key
        or row["kind"] != step.kind
        or row["requires_approval"] != 1
    ):
        raise WorkflowIntegrityError("Step integrity check failed")

    if row["state"] not in {
        "PENDING",
        "AWAITING_APPROVAL",
        "READY",
    }:
        raise AuthorizationRequired("Step is not approvable")

    capability = capabilities(
        step.operation.provider,
        step.operation.operation,
    )

    if capability.mode != "ASSISTED":
        raise AuthorizationRequired("Only assisted actions are supported")

    return {
        "contract_version": 1,
        "actor_id": owner_id,
        "workflow_id": workflow_id,
        "revision": revision,
        "step_id": step_id,
        "plan_hash": row["plan_hash"],
        "operation_key": expected_key,
        "operation": operation,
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


def preview_action(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    revision: int = 1,
) -> dict:
    with transaction(db):
        action = describe_action(db, workflow_id, owner_id, step_id, revision)

        return {
            "action": action,
            "action_hash": sha256(canonical_json(action)),
        }


def grant_approval(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    reviewed_hash: str,
    ttl_seconds: int,
    revision: int = 1,
) -> str:
    if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= MAX_APPROVAL_SECONDS:
        raise ValueError("Invalid approval duration")

    approval_id = uuid4().hex

    with transaction(db):
        action = describe_action(db, workflow_id, owner_id, step_id, revision)

        payload = canonical_json(action)
        action_hash = sha256(payload)

        if reviewed_hash != action_hash:
            raise AuthorizationRequired("Reviewed action has changed")

        now = consent.current_epoch()

        db.execute(
            """
            INSERT INTO approvals (
                id, workflow_id, revision, step_id,
                actor_id, plan_hash, action_hash,
                action_json, granted_at, expires_at,
                revoked_at, consumed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
            """,
            (
                approval_id,
                workflow_id,
                revision,
                step_id,
                owner_id,
                action["plan_hash"],
                action_hash,
                payload,
                now,
                now + ttl_seconds,
            ),
        )

        record_event(
            db,
            workflow_id,
            owner_id,
            "APPROVAL_GRANTED",
            revision=revision,
            step_id=step_id,
            approval_id=approval_id,
        )

    return approval_id


def require_approval(
    db: sqlite3.Connection,
    approval_id: str,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    revision: int = 1,
) -> None:
    action = describe_action(db, workflow_id, owner_id, step_id, revision)

    payload = canonical_json(action)
    action_hash = sha256(payload)
    now = consent.current_epoch()

    row = db.execute(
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
          AND granted_at <= ?
          AND expires_at > ?
          AND revoked_at IS NULL
          AND consumed_at IS NULL
        """,
        (
            approval_id,
            workflow_id,
            revision,
            step_id,
            owner_id,
            action["plan_hash"],
            action_hash,
            payload,
            now,
            now,
        ),
    ).fetchone()

    if row is None:
        raise AuthorizationRequired("Valid action approval is required")


def revoke_approval(
    db: sqlite3.Connection,
    approval_id: str,
    workflow_id: str,
    owner_id: str,
) -> None:
    from .repository import get_workflow

    with transaction(db):
        get_workflow(db, workflow_id, owner_id)

        row = db.execute(
            "SELECT revision, step_id FROM approvals "
            "WHERE id = ? AND workflow_id = ? AND actor_id = ? "
            "AND revoked_at IS NULL AND consumed_at IS NULL",
            (approval_id, workflow_id, owner_id),
        ).fetchone()
        if row is None:
            raise AuthorizationRequired("Approval cannot be revoked")

        result = db.execute(
            """
            UPDATE approvals
            SET revoked_at = MAX(?, granted_at)
            WHERE id = ?
              AND workflow_id = ?
              AND actor_id = ?
              AND revoked_at IS NULL
              AND consumed_at IS NULL
            """,
            (
                consent.current_epoch(),
                approval_id,
                workflow_id,
                owner_id,
            ),
        )

        if result.rowcount != 1:
            raise AuthorizationRequired("Approval cannot be revoked")

        record_event(
            db,
            workflow_id,
            owner_id,
            "APPROVAL_REVOKED",
            revision=row["revision"],
            step_id=row["step_id"],
            approval_id=approval_id,
        )
