from .states import STEP_TRANSITIONS, WORKFLOW_TRANSITIONS

EVENT_RULES = {
    "WORKFLOW_CREATED": ("CITIZEN", "WORKFLOW_VALIDATED", "RECORDED"),
    "WORKFLOW_TRANSITION": ("SYSTEM", "STATE_CHANGED", "RECORDED"),
    "STEP_TRANSITION": ("SYSTEM", "STATE_CHANGED", "RECORDED"),
    "CONSENT_GRANTED": ("CITIZEN", "CONSENT_RECORDED", "RECORDED"),
    "CONSENT_REVOKED": ("CITIZEN", "CONSENT_WITHDRAWN", "RECORDED"),
    "APPROVAL_GRANTED": ("CITIZEN", "APPROVAL_RECORDED", "RECORDED"),
    "APPROVAL_REVOKED": ("CITIZEN", "APPROVAL_WITHDRAWN", "RECORDED"),
    "AUTHORIZATION_DENIED": ("SYSTEM", "AUTHORIZATION_REJECTED", "DENIED"),
    "OPERATION_CLAIMED": ("SYSTEM", "CLAIM_ACCEPTED", "RECORDED"),
    "DISPATCH_STARTED": ("SYSTEM", "DISPATCH_AUTHORIZED", "RECORDED"),
    "HANDOFF_PREPARED": ("SYSTEM", "HANDOFF_PREPARED", "AWAITING_USER"),
    "HANDOFF_ACKNOWLEDGED": ("CITIZEN", "HANDOFF_REVIEWED", "RECORDED"),
    "RECONCILIATION_REQUIRED": (
        "SYSTEM",
        "ADAPTER_OUTCOME_UNKNOWN",
        "RECONCILIATION_REQUIRED",
    ),
    "VALIDATION_COMPLETED": (
        "SYSTEM",
        "LOCAL_HANDOFFS_VALIDATED",
        "LOCAL_COMPLETED",
    ),
    "REVIEW_CONFIRMED": (
        "CITIZEN",
        "LOCAL_REVIEW_CONFIRMED",
        "LOCAL_COMPLETED",
    ),
    "WORKFLOW_FINALIZED": (
        "SYSTEM",
        "LOCAL_WORKFLOW_COMPLETED",
        "LOCAL_COMPLETED",
    ),
}

ATTEMPT_TRANSITIONS = {
    "OPERATION_CLAIMED": (None, "CLAIMED"),
    "DISPATCH_STARTED": ("CLAIMED", "DISPATCHING"),
    "HANDOFF_PREPARED": ("DISPATCHING", "AWAITING_USER"),
    "HANDOFF_ACKNOWLEDGED": (None, None),
    "RECONCILIATION_REQUIRED": ("DISPATCHING", "RECONCILIATION_REQUIRED"),
}

FIXED_TRANSITIONS = {
    "WORKFLOW_CREATED": (None, "VALIDATED"),
    "VALIDATION_COMPLETED": ("RUNNING", "COMPLETED"),
    "REVIEW_CONFIRMED": ("RUNNING", "COMPLETED"),
    "WORKFLOW_FINALIZED": ("EXECUTING", "COMPLETED"),
}

STEP_EVENTS = {
    "STEP_TRANSITION",
    "APPROVAL_GRANTED",
    "APPROVAL_REVOKED",
    "VALIDATION_COMPLETED",
    "REVIEW_CONFIRMED",
}


def valid_event_semantics(event) -> bool:
    event_type = event.event_type
    consent_events = {
        "CONSENT_GRANTED",
        "CONSENT_REVOKED",
    }

    approval_events = {
        "APPROVAL_GRANTED",
        "APPROVAL_REVOKED",
    }

    if (event.consent_id is not None) != (event_type in consent_events):
        return False

    if (event.approval_id is not None) != (event_type in approval_events):
        return False

    if EVENT_RULES.get(event_type) != (
        event.actor_kind,
        event.reason_code,
        event.outcome,
    ):
        return False

    states = (event.previous_state, event.next_state)

    if event_type in ATTEMPT_TRANSITIONS:
        return (
            event.step_id is not None
            and event.attempt_id is not None
            and event.mode == "ASSISTED"
            and states == ATTEMPT_TRANSITIONS[event_type]
        )

    if event.attempt_id is not None:
        return False

    if event_type == "AUTHORIZATION_DENIED":
        return states == (None, None) and event.mode in (None, "ASSISTED")

    if (event.step_id is not None) != (event_type in STEP_EVENTS):
        return False

    if event.mode is not None:
        return False

    if event_type == "WORKFLOW_TRANSITION":
        return event.next_state in WORKFLOW_TRANSITIONS.get(event.previous_state, set())

    if event_type == "STEP_TRANSITION":
        return event.next_state in STEP_TRANSITIONS.get(event.previous_state, set())

    return states == FIXED_TRANSITIONS.get(event_type, (None, None))
