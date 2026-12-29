import sqlite3

from . import consent
from .audit_integration import record_event
from .citizen_review import describe_review
from .database import transaction
from .integrity import verify_graph
from .repository import (
    WorkflowIntegrityError,
    canonical_json,
    get_workflow,
    sha256,
    utc_now,
)
from .states import (
    WorkflowState,
    validate_workflow_transition,
)
from .transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
    StaleState,
)


def finalize_workflow(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    revision: int = 1,
) -> dict:
    with transaction(db):
        consent.check_context(db, workflow_id, owner_id, revision)

        workflow = get_workflow(db, workflow_id, owner_id)

        if workflow["state"] != "EXECUTING":
            raise AuthorizationRequired("Workflow is not executing")

        plan = verify_graph(db, workflow_id, owner_id, revision)

        reviews = [step for step in plan.steps if step.kind == "review"]

        if len(reviews) != 1:
            raise WorkflowIntegrityError("Exactly one review is required")

        review_step = reviews[0]

        record = db.execute(
            """
            SELECT *
            FROM citizen_reviews
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
              AND actor_id = ?
            """,
            (
                workflow_id,
                revision,
                review_step.id,
                owner_id,
            ),
        ).fetchone()

        if record is None:
            raise DependencyIncomplete("Citizen confirmation required")

        review = describe_review(
            db,
            workflow_id,
            owner_id,
            review_step.id,
            revision,
            verify_completed=True,
        )

        payload = canonical_json(review)
        review_hash = sha256(payload)

        if (
            record["review_json"] != payload
            or record["review_hash"] != review_hash
            or record["outcome"] != "LOCAL_REVIEW_CONFIRMED"
            or record["external_completion_verified"] != 0
            or record["confirmed_at"] > consent.current_epoch()
            or any(
                item["validated_at"] > record["confirmed_at"]
                for item in review["validations"]
            )
        ):
            raise WorkflowIntegrityError("Confirmed review evidence mismatch")

        unresolved = db.execute(
            """
            SELECT 1
            FROM execution_attempts
            WHERE workflow_id = ?
              AND revision = ?
              AND state != 'AWAITING_USER'
            LIMIT 1
            """,
            (workflow_id, revision),
        ).fetchone()

        if unresolved is not None:
            raise AuthorizationRequired("Unresolved execution attempts")

        validate_workflow_transition(
            WorkflowState.EXECUTING,
            WorkflowState.COMPLETED,
        )

        updated = db.execute(
            """
            UPDATE workflows
            SET state = 'COMPLETED',
                updated_at = ?
            WHERE id = ?
              AND owner_id = ?
              AND state = 'EXECUTING'
            """,
            (
                utc_now(),
                workflow_id,
                owner_id,
            ),
        )

        if updated.rowcount != 1:
            raise StaleState("Workflow state has changed")

        record_event(
            db,
            workflow_id,
            owner_id,
            "WORKFLOW_FINALIZED",
            revision=revision,
            previous_state="EXECUTING",
            next_state="COMPLETED",
        )

        return {
            "workflow_id": workflow_id,
            "revision": revision,
            "state": "COMPLETED",
            "outcome": "LOCAL_WORKFLOW_COMPLETED",
            "review_hash": review_hash,
            "external_completion_verified": False,
        }
