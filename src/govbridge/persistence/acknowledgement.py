import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict

from . import consent
from .audit_integration import record_event
from .database import transaction
from .integrity import verify_graph
from .repository import WorkflowNotFound, get_workflow
from .transitions import AuthorizationRequired


class AcknowledgementResult(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    attempt_id: str
    workflow_id: str
    revision: int
    step_id: str
    acknowledged_at: int

    acknowledgement: Literal["HANDOFF_REVIEWED"] = "HANDOFF_REVIEWED"

    external_completion_verified: Literal[False] = False


def acknowledge_handoff(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    attempt_id: str,
    reviewed_hash: str,
    revision: int = 1,
) -> AcknowledgementResult:
    with transaction(db):
        consent.check_context(db, workflow_id, owner_id, revision)

        workflow = get_workflow(db, workflow_id, owner_id)

        if workflow["state"] not in {
            "EXECUTING",
            "AWAITING_USER",
        }:
            raise AuthorizationRequired("Workflow cannot accept acknowledgement")

        verify_graph(db, workflow_id, owner_id, revision)

        row = db.execute(
            """
            SELECT e.*, evidence.recorded_at,
                   s.state AS step_state
            FROM execution_attempts AS e
            JOIN execution_evidence AS evidence
              ON evidence.attempt_id = e.id
            JOIN workflow_steps AS s
              ON s.workflow_id = e.workflow_id
             AND s.revision = e.revision
             AND s.step_id = e.step_id
            WHERE e.id = ?
              AND e.workflow_id = ?
              AND e.revision = ?
              AND e.actor_id = ?
            """,
            (
                attempt_id,
                workflow_id,
                revision,
                owner_id,
            ),
        ).fetchone()

        if row is None:
            raise WorkflowNotFound("Handoff evidence not found")

        if (
            row["state"] != "AWAITING_USER"
            or row["step_state"] != "AWAITING_USER"
            or row["outcome_code"] != "HANDOFF_PREPARED"
            or row["action_hash"] != reviewed_hash
        ):
            raise AuthorizationRequired("Handoff acknowledgement denied")

        existing = db.execute(
            """
            SELECT attempt_id
            FROM handoff_acknowledgements
            WHERE attempt_id = ?
            """,
            (attempt_id,),
        ).fetchone()

        if existing is not None:
            raise AuthorizationRequired("Handoff already acknowledged")

        now = consent.current_epoch()

        if now < row["recorded_at"]:
            raise AuthorizationRequired("Invalid acknowledgement timestamp")

        db.execute(
            """
            INSERT INTO handoff_acknowledgements (
                attempt_id,
                actor_id,
                action_hash,
                acknowledged_at,
                acknowledgement,
                external_completion_verified
            )
            VALUES (?, ?, ?, ?, 'HANDOFF_REVIEWED', 0)
            """,
            (
                attempt_id,
                owner_id,
                reviewed_hash,
                now,
            ),
        )

        record_event(
            db,
            workflow_id,
            owner_id,
            "HANDOFF_ACKNOWLEDGED",
            revision=revision,
            step_id=row["step_id"],
            attempt_id=attempt_id,
            mode="ASSISTED",
        )

        return AcknowledgementResult(
            attempt_id=attempt_id,
            workflow_id=workflow_id,
            revision=revision,
            step_id=row["step_id"],
            acknowledged_at=now,
        )
