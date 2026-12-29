import json
import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict

from govbridge.capabilities import capabilities

from . import consent
from .audit_integration import record_event
from .database import transaction
from .integrity import verify_graph
from .repository import (
    WorkflowNotFound,
    canonical_json,
    get_workflow,
    sha256,
    utc_now,
)
from .states import StepState, validate_step_transition
from .transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
    StaleState,
)


class ValidationResult(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    workflow_id: str
    revision: int
    step_id: str
    evidence_count: int
    evidence_hash: str

    outcome: Literal["LOCAL_HANDOFFS_VALIDATED"] = "LOCAL_HANDOFFS_VALIDATED"

    external_completion_verified: Literal[False] = False


def execute_validation(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str,
    revision: int = 1,
) -> ValidationResult:
    with transaction(db):
        consent.check_context(db, workflow_id, owner_id, revision)

        workflow = get_workflow(db, workflow_id, owner_id)

        if workflow["state"] != "EXECUTING":
            raise AuthorizationRequired("Workflow is not executing")

        plan = verify_graph(db, workflow_id, owner_id, revision)

        steps = {step.id: step for step in plan.steps}

        step = steps.get(step_id)

        if step is None:
            raise WorkflowNotFound("Validation step not found")

        if step.kind != "validation" or step.requires_approval or not step.dependencies:
            raise AuthorizationRequired("Unsupported validation step")

        if any(
            item.kind != "review" for item in plan.steps if step_id in item.dependencies
        ):
            raise AuthorizationRequired(
                "Validation cannot authorize downstream operations"
            )

        row = db.execute(
            """
            SELECT state FROM workflow_steps
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
            """,
            (workflow_id, revision, step_id),
        ).fetchone()

        if row["state"] != "PENDING":
            raise AuthorizationRequired("Validation step is not pending")

        evidence = []
        now = consent.current_epoch()

        for dependency in sorted(step.dependencies):
            parent = steps[dependency]

            if parent.kind != "provider" or parent.operation is None:
                raise AuthorizationRequired("Unsupported validation dependency")

            record = db.execute(
                """
                SELECT e.id, e.action_hash,
                       a.action_json,
                       v.handoff_url,
                       v.recorded_at,
                       h.acknowledged_at
                FROM execution_attempts AS e
                JOIN execution_evidence AS v
                  ON v.attempt_id = e.id
                JOIN handoff_acknowledgements AS h
                  ON h.attempt_id = e.id
                JOIN approvals AS a
                  ON a.id = e.approval_id
                JOIN workflow_steps AS s
                  ON s.workflow_id = e.workflow_id
                 AND s.revision = e.revision
                 AND s.step_id = e.step_id
                WHERE e.workflow_id = ?
                  AND e.revision = ?
                  AND e.step_id = ?
                  AND e.actor_id = ?
                  AND e.state = 'AWAITING_USER'
                  AND e.outcome_code = 'HANDOFF_PREPARED'
                  AND s.state = 'AWAITING_USER'
                  AND h.actor_id = e.actor_id
                  AND h.action_hash = e.action_hash
                  AND a.action_hash = e.action_hash
                  AND h.acknowledgement = 'HANDOFF_REVIEWED'
                  AND h.external_completion_verified = 0
                  AND v.external_completion_verified = 0
                  AND h.acknowledged_at >= v.recorded_at
                  AND h.acknowledged_at <= ?
                """,
                (
                    workflow_id,
                    revision,
                    dependency,
                    owner_id,
                    now,
                ),
            ).fetchone()

            if record is None:
                raise DependencyIncomplete("Acknowledged handoff required")

            action = json.loads(record["action_json"])

            capability = capabilities(
                parent.operation.provider,
                parent.operation.operation,
            )

            if (
                sha256(record["action_json"]) != record["action_hash"]
                or capability.mode != "ASSISTED"
                or action["operation"] != parent.operation.model_dump(mode="json")
                or action["capability"] != capability.model_dump(mode="json")
                or action["data_fields_shared"] != []
                or record["handoff_url"] != capability.url
            ):
                raise AuthorizationRequired("Handoff evidence integrity failure")

            evidence.append(
                {
                    "step_id": dependency,
                    "attempt_id": record["id"],
                    "action_hash": record["action_hash"],
                    "acknowledged_at": record["acknowledged_at"],
                    "external_completion_verified": False,
                }
            )

        payload = canonical_json(evidence)
        evidence_hash = sha256(payload)

        current = StepState.PENDING

        for target in (
            StepState.READY,
            StepState.RUNNING,
        ):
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
                    utc_now(),
                    workflow_id,
                    revision,
                    step_id,
                    current,
                ),
            )

            if updated.rowcount != 1:
                raise StaleState("Validation step has changed")

            current = target

        db.execute(
            """
            INSERT INTO validation_results
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                'LOCAL_HANDOFFS_VALIDATED', 0
            )
            """,
            (
                workflow_id,
                revision,
                step_id,
                owner_id,
                payload,
                evidence_hash,
                now,
            ),
        )

        validate_step_transition(
            StepState.RUNNING,
            StepState.COMPLETED,
        )

        updated = db.execute(
            """
            UPDATE workflow_steps
            SET state = 'COMPLETED', updated_at = ?
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
              AND state = 'RUNNING'
            """,
            (
                utc_now(),
                workflow_id,
                revision,
                step_id,
            ),
        )

        if updated.rowcount != 1:
            raise StaleState("Validation step has changed")

        record_event(
            db,
            workflow_id,
            owner_id,
            "VALIDATION_COMPLETED",
            revision=revision,
            step_id=step_id,
            previous_state="RUNNING",
            next_state="COMPLETED",
        )

        return ValidationResult(
            workflow_id=workflow_id,
            revision=revision,
            step_id=step_id,
            evidence_count=len(evidence),
            evidence_hash=evidence_hash,
        )
