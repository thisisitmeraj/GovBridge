import sqlite3

from pydantic import BaseModel, ConfigDict

from . import consent
from .aggregation import (
    ProgressFacts,
    ProgressStatus,
    derive_progress,
)
from .database import transaction
from .integrity import verify_graph
from .repository import (
    WorkflowIntegrityError,
    get_workflow,
    sha256,
)
from .states import WorkflowState
from .transitions import AuthorizationRequired


class WorkflowProgress(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    workflow_id: str
    revision: int
    workflow_state: WorkflowState
    status: ProgressStatus
    facts: ProgressFacts


def collect_progress(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    revision: int = 1,
) -> WorkflowProgress:
    with transaction(db):
        workflow = get_workflow(db, workflow_id, owner_id)

        current_revision = db.execute(
            """
            SELECT MAX(revision)
            FROM workflow_revisions
            WHERE workflow_id = ?
            """,
            (workflow_id,),
        ).fetchone()[0]

        if current_revision != revision:
            raise AuthorizationRequired("Inactive workflow revision")

        plan = verify_graph(db, workflow_id, owner_id, revision)

        rows = db.execute(
            """
            SELECT step_id, state, operation_key
            FROM workflow_steps
            WHERE workflow_id = ?
              AND revision = ?
            """,
            (workflow_id, revision),
        ).fetchall()

        stored = {row["step_id"]: row for row in rows}

        states = {key: row["state"] for key, row in stored.items()}

        flags = {
            "uncertain_outcome": False,
            "active_execution": False,
            "approval_required": False,
            "acknowledgement_required": False,
            "validation_required": False,
            "review_required": False,
            "local_review_confirmed": False,
            "failed_step": False,
            "blocked_step": False,
        }

        acknowledged = set()
        validated = set()
        reviewed = set()

        now = consent.current_epoch()

        for step in plan.steps:
            state = states[step.id]

            if state == "RECONCILIATION_REQUIRED":
                flags["uncertain_outcome"] = True

            if state == "FAILED":
                flags["failed_step"] = True

            if state in {"BLOCKED", "CANCELLED"}:
                flags["blocked_step"] = True

            if step.kind != "provider":
                continue

            attempt = db.execute(
                """
                SELECT e.*,
                       a.expires_at,
                       a.revoked_at,
                       a.consumed_at,
                       a.action_hash AS approval_hash,
                       a.actor_id AS approval_actor
                FROM execution_attempts AS e
                JOIN approvals AS a
                  ON a.id = e.approval_id
                WHERE e.workflow_id = ?
                  AND e.revision = ?
                  AND e.step_id = ?
                """,
                (workflow_id, revision, step.id),
            ).fetchone()

            if attempt is None:
                if state in {
                    "RUNNING",
                    "AWAITING_USER",
                    "COMPLETED",
                }:
                    flags["uncertain_outcome"] = True

                elif state in {
                    "PENDING",
                    "AWAITING_APPROVAL",
                    "READY",
                }:
                    if all(
                        states[parent] == "COMPLETED" for parent in step.dependencies
                    ):
                        flags["approval_required"] = True
                    else:
                        flags["blocked_step"] = True

                continue

            if (
                attempt["actor_id"] != owner_id
                or attempt["approval_actor"] != owner_id
                or attempt["operation_key"] != stored[step.id]["operation_key"]
                or attempt["action_hash"] != attempt["approval_hash"]
                or attempt["consumed_at"] != attempt["claimed_at"]
            ):
                raise WorkflowIntegrityError("Attempt identity mismatch")

            attempt_state = attempt["state"]

            if attempt_state == "CLAIMED":
                if state != "RUNNING":
                    flags["uncertain_outcome"] = True

                elif attempt["expires_at"] <= now or attempt["revoked_at"] is not None:
                    flags["blocked_step"] = True

                elif all(states[parent] == "COMPLETED" for parent in step.dependencies):
                    flags["active_execution"] = True

                else:
                    flags["blocked_step"] = True

            elif attempt_state == "DISPATCHING":
                if state == "RUNNING":
                    flags["active_execution"] = True
                else:
                    flags["uncertain_outcome"] = True

            elif attempt_state == "AWAITING_USER":
                evidence = db.execute(
                    """
                    SELECT *
                    FROM execution_evidence
                    WHERE attempt_id = ?
                    """,
                    (attempt["id"],),
                ).fetchone()

                if (
                    state != "AWAITING_USER"
                    or attempt["outcome_code"] != "HANDOFF_PREPARED"
                    or evidence is None
                    or evidence["external_completion_verified"] != 0
                    or evidence["recorded_at"] > now
                ):
                    flags["uncertain_outcome"] = True
                    continue

                acknowledgement = db.execute(
                    """
                    SELECT *
                    FROM handoff_acknowledgements
                    WHERE attempt_id = ?
                    """,
                    (attempt["id"],),
                ).fetchone()

                if acknowledgement is None:
                    flags["acknowledgement_required"] = True
                    continue

                if (
                    acknowledgement["actor_id"] != owner_id
                    or acknowledgement["action_hash"] != attempt["action_hash"]
                    or acknowledgement["acknowledgement"] != "HANDOFF_REVIEWED"
                    or acknowledgement["external_completion_verified"] != 0
                    or not (
                        evidence["recorded_at"]
                        <= acknowledgement["acknowledged_at"]
                        <= now
                    )
                ):
                    raise WorkflowIntegrityError("Invalid acknowledgement evidence")

                acknowledged.add(step.id)

            elif attempt_state == "FAILED":
                flags["failed_step"] = True

            else:
                flags["uncertain_outcome"] = True

        for step in plan.steps:
            if step.kind != "validation":
                continue

            state = states[step.id]

            record = db.execute(
                """
                SELECT *
                FROM validation_results
                WHERE workflow_id = ?
                  AND revision = ?
                  AND step_id = ?
                """,
                (workflow_id, revision, step.id),
            ).fetchone()

            if state == "COMPLETED":
                if (
                    record is None
                    or record["actor_id"] != owner_id
                    or record["external_completion_verified"] != 0
                    or record["validated_at"] > now
                    or sha256(record["evidence_json"]) != record["evidence_hash"]
                    or not set(step.dependencies).issubset(acknowledged)
                ):
                    raise WorkflowIntegrityError("Invalid validation record")

                validated.add(step.id)

            elif record is not None:
                raise WorkflowIntegrityError("Validation state mismatch")

            elif (
                state == "PENDING"
                and step.dependencies
                and set(step.dependencies).issubset(acknowledged)
            ):
                flags["validation_required"] = True

        for step in plan.steps:
            if step.kind != "review":
                continue

            state = states[step.id]

            record = db.execute(
                """
                SELECT *
                FROM citizen_reviews
                WHERE workflow_id = ?
                  AND revision = ?
                  AND step_id = ?
                """,
                (workflow_id, revision, step.id),
            ).fetchone()

            if state == "COMPLETED":
                if (
                    record is None
                    or record["actor_id"] != owner_id
                    or record["external_completion_verified"] != 0
                    or record["confirmed_at"] > now
                    or sha256(record["review_json"]) != record["review_hash"]
                    or not set(step.dependencies).issubset(validated)
                ):
                    raise WorkflowIntegrityError("Invalid citizen review record")

                reviewed.add(step.id)

            elif record is not None:
                raise WorkflowIntegrityError("Review state mismatch")

            elif (
                state in {"PENDING", "AWAITING_APPROVAL"}
                and step.dependencies
                and set(step.dependencies).issubset(validated)
            ):
                flags["review_required"] = True

        provider_ids = {step.id for step in plan.steps if step.kind == "provider"}

        validation_ids = {step.id for step in plan.steps if step.kind == "validation"}

        review_ids = {step.id for step in plan.steps if step.kind == "review"}

        flags["local_review_confirmed"] = bool(
            provider_ids
            and validation_ids
            and review_ids
            and acknowledged == provider_ids
            and validated == validation_ids
            and reviewed == review_ids
        )

        facts = ProgressFacts(
            workflow_state=WorkflowState(workflow["state"]),
            **flags,
        )

        return WorkflowProgress(
            workflow_id=workflow_id,
            revision=revision,
            workflow_state=facts.workflow_state,
            status=derive_progress(facts),
            facts=facts,
        )
