import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from govbridge.planning.graph import DependencyPlan
from govbridge.planning.travel_policy import validate_travel_plan

from .audit_integration import record_event
from .database import transaction


class WorkflowNotFound(LookupError):
    pass


class WorkflowIntegrityError(RuntimeError):
    pass


def canonical_json(data: dict) -> str:
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def create_workflow(
    db: sqlite3.Connection,
    owner_id: str,
    plan: DependencyPlan,
) -> str:
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise ValueError("Owner is required")

    validate_travel_plan(plan)

    workflow_id = uuid4().hex
    revision = 1
    now = utc_now()

    with transaction(db):
        db.execute(
            "INSERT INTO workflows VALUES (?, ?, ?, ?, ?)",
            (workflow_id, owner_id, "VALIDATED", now, now),
        )

        _insert_revision(db, workflow_id, revision, plan, now)

        record_event(
            db,
            workflow_id,
            owner_id,
            "WORKFLOW_CREATED",
            revision=revision,
            next_state="VALIDATED",
        )

    return workflow_id


def _insert_revision(
    db: sqlite3.Connection,
    workflow_id: str,
    revision: int,
    plan: DependencyPlan,
    now: str,
    *,
    provider_state: str = "PENDING",
) -> None:
    if not db.in_transaction:
        raise RuntimeError("Revision insertion requires an active transaction")

    payload = canonical_json(plan.model_dump(mode="json"))
    plan_hash = sha256(payload)

    db.execute(
        "INSERT INTO workflow_revisions VALUES (?, ?, ?, ?, ?)",
        (workflow_id, revision, payload, plan_hash, now),
    )

    for step in plan.steps:
        operation = (
            canonical_json(step.operation.model_dump(mode="json"))
            if step.operation is not None
            else None
        )

        operation_key = sha256(f"{workflow_id}:{revision}:{step.id}:{plan_hash}")

        db.execute(
            "INSERT INTO workflow_steps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                workflow_id,
                revision,
                step.id,
                step.kind,
                provider_state if step.kind == "provider" else "PENDING",
                operation,
                int(step.requires_approval),
                operation_key,
                now,
                now,
            ),
        )

    for step in plan.steps:
        for dependency in step.dependencies:
            db.execute(
                "INSERT INTO step_dependencies VALUES (?, ?, ?, ?)",
                (
                    workflow_id,
                    revision,
                    step.id,
                    dependency,
                ),
            )


def get_workflow(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
) -> dict:
    row = db.execute(
        "SELECT * FROM workflows WHERE id = ? AND owner_id = ?",
        (workflow_id, owner_id),
    ).fetchone()

    if row is None:
        raise WorkflowNotFound("Workflow not found")

    return dict(row)


def load_plan(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    revision: int = 1,
) -> DependencyPlan:
    get_workflow(db, workflow_id, owner_id)

    row = db.execute(
        "SELECT plan_json, plan_hash FROM workflow_revisions "
        "WHERE workflow_id = ? AND revision = ?",
        (workflow_id, revision),
    ).fetchone()

    if row is None:
        raise WorkflowNotFound("Workflow revision not found")

    if sha256(row["plan_json"]) != row["plan_hash"]:
        raise WorkflowIntegrityError("Plan integrity check failed")

    return DependencyPlan.model_validate_json(row["plan_json"])


def list_steps(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    revision: int = 1,
) -> list[dict]:
    get_workflow(db, workflow_id, owner_id)

    rows = db.execute(
        "SELECT * FROM workflow_steps "
        "WHERE workflow_id = ? AND revision = ? "
        "ORDER BY step_id",
        (workflow_id, revision),
    ).fetchall()

    return [dict(row) for row in rows]
