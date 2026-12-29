from enum import StrEnum

from .states import InvalidTransition


class AttemptState(StrEnum):
    CLAIMED = "CLAIMED"
    DISPATCHING = "DISPATCHING"
    AWAITING_USER = "AWAITING_USER"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"


A = AttemptState

ATTEMPT_TRANSITIONS = {
    A.CLAIMED: {
        A.DISPATCHING,
        A.FAILED,
    },
    A.DISPATCHING: {
        A.AWAITING_USER,
        A.FAILED,
        A.RECONCILIATION_REQUIRED,
    },
    A.AWAITING_USER: set(),
    A.SUCCEEDED: set(),
    A.FAILED: set(),
    A.RECONCILIATION_REQUIRED: set(),
}


def validate_attempt_transition(
    current: AttemptState,
    target: AttemptState,
) -> None:
    if target not in ATTEMPT_TRANSITIONS[current]:
        raise InvalidTransition(f"Attempt transition denied: {current} -> {target}")
