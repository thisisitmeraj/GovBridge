import sqlite3

from .audit_integration import record_event
from .database import transaction
from .repository import WorkflowNotFound, get_workflow, utc_now
from .states import (
    InvalidTransition,
    StepState,
    WorkflowState,
    validate_step_transition,
    validate_workflow_transition,
)


class StaleState(InvalidTransition):
    pass


class AuthorizationRequired(InvalidTransition):
    pass


class DependencyIncomplete(InvalidTransition):
    pass


def require_current_revision(db, workflow_id, revision):
    latest = db.execute(
        "SELECT MAX(revision) FROM workflow_revisions WHERE workflow_id = ?",
        (workflow_id,),
    ).fetchone()[0]
    if type(revision) is not int or latest != revision:
        raise AuthorizationRequired("Revision is not current")


def transition_workflow(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    expected: WorkflowState,
    target: WorkflowState,
    revision: int = 1,
) -> None:
    with transaction(db):
        workflow = get_workflow(db, workflow_id, owner_id)
        require_current_revision(db, workflow_id, revision)
        current = WorkflowState(workflow["state"])

        if current != expected:
            raise StaleState("Workflow state has changed")

        validate_workflow_transition(current, target)

        if target == WorkflowState.EXECUTING:
            raise AuthorizationRequired("Execution authorization is not enabled")

        if target == WorkflowState.COMPLETED:
            raise AuthorizationRequired("Outcome verification is not enabled")

        if target == WorkflowState.REPLANNING:
            raise InvalidTransition("Use revision supersession to replan")

        _update_workflow_state(db, workflow_id, owner_id, revision, current, target)


def _update_workflow_state(db, workflow_id, owner_id, revision, current, target):
    result = db.execute(
        "UPDATE workflows SET state = ?, updated_at = ? "
        "WHERE id = ? AND owner_id = ? AND state = ?",
        (target, utc_now(), workflow_id, owner_id, current),
    )

    if result.rowcount != 1:
        raise StaleState("Workflow state has changed")

    record_event(
        db,
        workflow_id,
        owner_id,
        "WORKFLOW_TRANSITION",
        revision=revision,
        previous_state=current.value,
        next_state=target.value,
    )


def transition_step(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    expected: StepState,
    target: StepState,
    revision: int = 1,
) -> None:
    with transaction(db):
        workflow = get_workflow(db, workflow_id, owner_id)

        require_current_revision(db, workflow_id, revision)

        if workflow["state"] not in {
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
            WorkflowState.EXECUTING,
        }:
            raise InvalidTransition("Workflow does not permit step transitions")

        row = db.execute(
            "SELECT * FROM workflow_steps "
            "WHERE workflow_id = ? AND revision = ? AND step_id = ?",
            (workflow_id, revision, step_id),
        ).fetchone()

        if row is None:
            raise WorkflowNotFound("Workflow step not found")

        current = StepState(row["state"])

        if current != expected:
            raise StaleState("Step state has changed")

        validate_step_transition(current, target)

        if target in {StepState.READY, StepState.RUNNING}:
            if row["requires_approval"]:
                raise AuthorizationRequired("Step requires authorization")

            incomplete = db.execute(
                """
                SELECT 1
                FROM step_dependencies AS d
                JOIN workflow_steps AS s
                  ON s.workflow_id = d.workflow_id
                 AND s.revision = d.revision
                 AND s.step_id = d.depends_on
                WHERE d.workflow_id = ?
                  AND d.revision = ?
                  AND d.step_id = ?
                  AND s.state != 'COMPLETED'
                LIMIT 1
                """,
                (workflow_id, revision, step_id),
            ).fetchone()

            if incomplete is not None:
                raise DependencyIncomplete("Step dependencies are incomplete")

        if target in {
            StepState.RUNNING,
            StepState.COMPLETED,
            StepState.AWAITING_USER,
        }:
            raise AuthorizationRequired("Durable executor is not enabled")

        result = db.execute(
            "UPDATE workflow_steps SET state = ?, updated_at = ? "
            "WHERE workflow_id = ? AND revision = ? "
            "AND step_id = ? AND state = ?",
            (
                target,
                utc_now(),
                workflow_id,
                revision,
                step_id,
                expected,
            ),
        )

        if result.rowcount != 1:
            raise StaleState("Step state has changed")

        record_event(
            db,
            workflow_id,
            owner_id,
            "STEP_TRANSITION",
            revision=revision,
            step_id=step_id,
            previous_state=current.value,
            next_state=target.value,
        )
