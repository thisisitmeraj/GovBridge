import sqlite3
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from . import consent
from .audit_policy import valid_event_semantics
from .repository import get_workflow
from .states import StepState, WorkflowState
from .transitions import AuthorizationRequired

EventType = Literal[
    "WORKFLOW_CREATED",
    "WORKFLOW_TRANSITION",
    "STEP_TRANSITION",
    "CONSENT_GRANTED",
    "CONSENT_REVOKED",
    "APPROVAL_GRANTED",
    "APPROVAL_REVOKED",
    "AUTHORIZATION_DENIED",
    "OPERATION_CLAIMED",
    "DISPATCH_STARTED",
    "HANDOFF_PREPARED",
    "HANDOFF_ACKNOWLEDGED",
    "RECONCILIATION_REQUIRED",
    "VALIDATION_COMPLETED",
    "REVIEW_CONFIRMED",
    "WORKFLOW_FINALIZED",
]

ReasonCode = Literal[
    "WORKFLOW_VALIDATED",
    "STATE_CHANGED",
    "CONSENT_RECORDED",
    "CONSENT_WITHDRAWN",
    "APPROVAL_RECORDED",
    "APPROVAL_WITHDRAWN",
    "AUTHORIZATION_REJECTED",
    "CLAIM_ACCEPTED",
    "DISPATCH_AUTHORIZED",
    "HANDOFF_PREPARED",
    "HANDOFF_REVIEWED",
    "ADAPTER_OUTCOME_UNKNOWN",
    "LOCAL_HANDOFFS_VALIDATED",
    "LOCAL_REVIEW_CONFIRMED",
    "LOCAL_WORKFLOW_COMPLETED",
]

ALLOWED_STATES = (
    {state.value for state in WorkflowState}
    | {state.value for state in StepState}
    | {
        "CLAIMED",
        "DISPATCHING",
        "SUCCEEDED",
    }
)

AGENT_IDENTITIES = {
    "transport",
    "documents",
    "permit",
}


class AuditEvent(BaseModel):
    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
    )

    event_type: EventType
    reason_code: ReasonCode

    actor_kind: Literal["CITIZEN", "SYSTEM", "AGENT"]

    actor_id: str = Field(
        min_length=1,
        max_length=128,
    )

    revision: int = Field(default=1, ge=1)

    step_id: str | None = Field(
        default=None,
        max_length=64,
    )

    attempt_id: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{32}$",
    )

    consent_id: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{32}$",
    )

    approval_id: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{32}$",
    )

    previous_state: str | None = None
    next_state: str | None = None

    mode: (
        Literal[
            "LIVE",
            "SANDBOX",
            "ASSISTED",
            "MOCK",
            "UNAVAILABLE",
        ]
        | None
    ) = None

    outcome: Literal[
        "RECORDED",
        "DENIED",
        "FAILED",
        "AWAITING_USER",
        "RECONCILIATION_REQUIRED",
        "LOCAL_COMPLETED",
    ] = "RECORDED"


def append_event(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    event: AuditEvent,
) -> str:
    if not db.in_transaction:
        raise AuthorizationRequired("Audit requires an active transaction")

    get_workflow(db, workflow_id, owner_id)

    if event.actor_kind == "CITIZEN":
        valid_actor = event.actor_id == owner_id
    elif event.actor_kind == "SYSTEM":
        valid_actor = event.actor_id == "govbridge"
    else:
        valid_actor = event.actor_id in AGENT_IDENTITIES

    if not valid_actor:
        raise AuthorizationRequired("Invalid audit actor")

    for state in (
        event.previous_state,
        event.next_state,
    ):
        if state is not None and state not in ALLOWED_STATES:
            raise AuthorizationRequired("Invalid audit state")

    if not valid_event_semantics(event):
        raise AuthorizationRequired("Invalid audit event semantics")

    event_id = uuid4().hex

    db.execute(
        """
        INSERT INTO audit_events (
            event_id,
            workflow_id,
            revision,
            step_id,
            attempt_id,
            actor_id,
            actor_kind,
            event_type,
            occurred_at,
            previous_state,
            next_state,
            mode,
            outcome,
            reason_code,
            consent_id,
            approval_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            workflow_id,
            event.revision,
            event.step_id,
            event.attempt_id,
            event.actor_id,
            event.actor_kind,
            event.event_type,
            consent.current_epoch(),
            event.previous_state,
            event.next_state,
            event.mode,
            event.outcome,
            event.reason_code,
            event.consent_id,
            event.approval_id,
        ),
    )
    return event_id


def list_audit_events(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    *,
    after_sequence: int = 0,
    limit: int = 50,
) -> list[dict]:
    get_workflow(db, workflow_id, owner_id)

    if (
        type(after_sequence) is not int
        or after_sequence < 0
        or after_sequence > 9223372036854775807
        or type(limit) is not int
        or not 1 <= limit <= 100
    ):
        raise ValueError("Invalid audit pagination")

    rows = db.execute(
        """
        SELECT
            e.sequence,
            e.event_id,
            e.workflow_id,
            e.revision,
            e.step_id,
            e.attempt_id,
            e.actor_id,
            e.actor_kind,
            e.event_type,
            e.occurred_at,
            e.previous_state,
            e.next_state,
            e.mode,
            e.outcome,
            e.reason_code,
            e.consent_id,
            e.approval_id
        FROM audit_events AS e
        JOIN workflows AS w
          ON w.id = e.workflow_id
        WHERE e.workflow_id = ?
          AND w.owner_id = ?
          AND e.sequence > ?
        ORDER BY e.sequence
        LIMIT ?
        """,
        (
            workflow_id,
            owner_id,
            after_sequence,
            limit,
        ),
    ).fetchall()

    return [dict(row) for row in rows]
