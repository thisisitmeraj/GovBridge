from enum import StrEnum


class WorkflowState(StrEnum):
    PLANNED = "PLANNED"
    VALIDATED = "VALIDATED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    EXECUTING = "EXECUTING"
    AWAITING_USER = "AWAITING_USER"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    REPLANNING = "REPLANNING"


class StepState(StrEnum):
    PENDING = "PENDING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    READY = "READY"
    RUNNING = "RUNNING"
    AWAITING_USER = "AWAITING_USER"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"


W = WorkflowState
S = StepState

WORKFLOW_TRANSITIONS = {
    W.PLANNED: {W.VALIDATED, W.CANCELLED, W.FAILED},
    W.VALIDATED: {
        W.AWAITING_APPROVAL,
        W.CANCELLED,
        W.REPLANNING,
    },
    W.AWAITING_APPROVAL: {
        W.EXECUTING,
        W.CANCELLED,
        W.REPLANNING,
    },
    W.EXECUTING: {
        W.REPLANNING,
        W.AWAITING_USER,
        W.AWAITING_APPROVAL,
        W.RECONCILIATION_REQUIRED,
        W.COMPLETED,
        W.FAILED,
    },
    W.AWAITING_USER: {
        W.AWAITING_APPROVAL,
        W.EXECUTING,
        W.RECONCILIATION_REQUIRED,
        W.REPLANNING,
    },
    W.RECONCILIATION_REQUIRED: {
        W.AWAITING_USER,
        W.REPLANNING,
        W.FAILED,
    },
    W.REPLANNING: {
        W.VALIDATED,
        W.FAILED,
        W.CANCELLED,
    },
    W.COMPLETED: set(),
    W.FAILED: set(),
    W.CANCELLED: set(),
}

STEP_TRANSITIONS = {
    S.PENDING: {
        S.AWAITING_APPROVAL,
        S.READY,
        S.BLOCKED,
        S.CANCELLED,
    },
    S.AWAITING_APPROVAL: {
        S.READY,
        S.BLOCKED,
        S.CANCELLED,
    },
    S.READY: {
        S.RUNNING,
        S.AWAITING_APPROVAL,
        S.BLOCKED,
        S.CANCELLED,
    },
    S.RUNNING: {
        S.AWAITING_USER,
        S.COMPLETED,
        S.FAILED,
        S.RECONCILIATION_REQUIRED,
    },
    S.AWAITING_USER: {
        S.COMPLETED,
        S.RECONCILIATION_REQUIRED,
        S.FAILED,
    },
    S.RECONCILIATION_REQUIRED: {
        S.COMPLETED,
        S.FAILED,
        S.AWAITING_USER,
    },
    S.BLOCKED: {
        S.PENDING,
        S.CANCELLED,
    },
    S.COMPLETED: set(),
    S.FAILED: set(),
    S.CANCELLED: set(),
}


class InvalidTransition(ValueError):
    pass


def validate_workflow_transition(
    current: WorkflowState,
    target: WorkflowState,
) -> None:
    if target not in WORKFLOW_TRANSITIONS[current]:
        raise InvalidTransition(f"Workflow transition denied: {current} -> {target}")


def validate_step_transition(
    current: StepState,
    target: StepState,
) -> None:
    if target not in STEP_TRANSITIONS[current]:
        raise InvalidTransition(f"Step transition denied: {current} -> {target}")
