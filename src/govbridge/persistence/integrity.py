import sqlite3

from govbridge.planning.travel_policy import validate_travel_plan

from .repository import (
    WorkflowIntegrityError,
    canonical_json,
    load_plan,
    sha256,
)


def verify_graph(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    revision: int = 1,
):
    plan = load_plan(db, workflow_id, owner_id, revision)

    validate_travel_plan(plan)

    row = db.execute(
        "SELECT plan_hash FROM workflow_revisions "
        "WHERE workflow_id = ? AND revision = ?",
        (workflow_id, revision),
    ).fetchone()

    plan_hash = row["plan_hash"]

    rows = db.execute(
        "SELECT * FROM workflow_steps WHERE workflow_id = ? AND revision = ?",
        (workflow_id, revision),
    ).fetchall()

    stored = {row["step_id"]: row for row in rows}

    expected = {step.id: step for step in plan.steps}

    if stored.keys() != expected.keys():
        raise WorkflowIntegrityError("Step membership mismatch")

    for step_id, step in expected.items():
        row = stored[step_id]

        operation = (
            canonical_json(step.operation.model_dump(mode="json"))
            if step.operation is not None
            else None
        )

        key = sha256(f"{workflow_id}:{revision}:{step_id}:{plan_hash}")

        if (
            row["kind"] != step.kind
            or row["operation_json"] != operation
            or row["requires_approval"] != int(step.requires_approval)
            or row["operation_key"] != key
        ):
            raise WorkflowIntegrityError("Step contract mismatch")

    dependencies = db.execute(
        "SELECT step_id, depends_on "
        "FROM step_dependencies "
        "WHERE workflow_id = ? AND revision = ?",
        (workflow_id, revision),
    ).fetchall()

    actual_edges = {(row["step_id"], row["depends_on"]) for row in dependencies}

    expected_edges = {
        (step.id, dependency) for step in plan.steps for dependency in step.dependencies
    }

    if actual_edges != expected_edges:
        raise WorkflowIntegrityError("Dependency graph mismatch")

    return plan
