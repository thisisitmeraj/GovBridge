import sqlite3

from pydantic import BaseModel, ConfigDict

from .approval import describe_action, require_approval
from .consent import check_context
from .denial_audit import authorization_transaction
from .integrity import verify_graph
from .repository import (
    WorkflowNotFound,
    canonical_json,
    sha256,
)
from .transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)


class AuthorizationResult(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    workflow_id: str
    revision: int
    step_id: str
    approval_id: str
    operation_key: str
    action_hash: str
    eligible: bool = True
    execution_enabled: bool = False


def check_authorization(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    approval_id: str,
    revision: int = 1,
) -> AuthorizationResult:
    if not db.in_transaction:
        raise RuntimeError("Authorization requires an active transaction")

    check_context(db, workflow_id, owner_id, revision)

    plan = verify_graph(db, workflow_id, owner_id, revision)

    step = next(
        (item for item in plan.steps if item.id == step_id),
        None,
    )

    if step is None:
        raise WorkflowNotFound("Step not found")

    if step.kind != "provider" or not step.requires_approval:
        raise AuthorizationRequired("Unsupported authorization action")

    rows = db.execute(
        "SELECT step_id, state "
        "FROM workflow_steps "
        "WHERE workflow_id = ? AND revision = ?",
        (workflow_id, revision),
    ).fetchall()

    states = {row["step_id"]: row["state"] for row in rows}

    if states[step_id] not in {
        "AWAITING_APPROVAL",
        "READY",
    }:
        raise AuthorizationRequired("Step is not eligible")

    for dependency in step.dependencies:
        if states[dependency] != "COMPLETED":
            raise DependencyIncomplete("Step dependencies are incomplete")

    action = describe_action(db, workflow_id, owner_id, step_id, revision)

    if action["capability"]["mode"] != "ASSISTED":
        raise AuthorizationRequired("Unsupported integration mode")

    if action["data_fields_shared"] != []:
        raise AuthorizationRequired("Data-sharing execution is disabled")

    require_approval(
        db,
        approval_id,
        workflow_id,
        owner_id,
        step_id,
        revision,
    )

    return AuthorizationResult(
        workflow_id=workflow_id,
        revision=revision,
        step_id=step_id,
        approval_id=approval_id,
        operation_key=action["operation_key"],
        action_hash=sha256(canonical_json(action)),
    )


def evaluate_authorization(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    approval_id: str,
    revision: int = 1,
) -> AuthorizationResult:
    with authorization_transaction(
        db,
        workflow_id,
        owner_id,
        revision,
        step_id=step_id,
    ):
        return check_authorization(
            db,
            workflow_id,
            owner_id,
            step_id,
            approval_id,
            revision,
        )
