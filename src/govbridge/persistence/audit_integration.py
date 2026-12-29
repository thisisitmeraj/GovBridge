import sqlite3

from .audit_policy import EVENT_RULES


def record_event(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    event_type: str,
    *,
    revision: int = 1,
    step_id: str | None = None,
    attempt_id: str | None = None,
    consent_id: str | None = None,
    approval_id: str | None = None,
    previous_state: str | None = None,
    next_state: str | None = None,
    mode: str | None = None,
) -> str:
    from .audit import AuditEvent, append_event
    from .transitions import AuthorizationRequired

    rule = EVENT_RULES.get(event_type)

    if rule is None:
        raise AuthorizationRequired("Unsupported audit event")

    actor_kind, reason_code, outcome = rule

    if actor_kind == "CITIZEN":
        actor_id = owner_id
    elif actor_kind == "SYSTEM":
        actor_id = "govbridge"
    else:
        raise AuthorizationRequired("Unsupported audit actor")

    event = AuditEvent.model_validate(
        {
            "event_type": event_type,
            "reason_code": reason_code,
            "actor_kind": actor_kind,
            "actor_id": actor_id,
            "revision": revision,
            "step_id": step_id,
            "attempt_id": attempt_id,
            "consent_id": consent_id,
            "approval_id": approval_id,
            "previous_state": previous_state,
            "next_state": next_state,
            "mode": mode,
            "outcome": outcome,
        }
    )

    return append_event(
        db,
        workflow_id,
        owner_id,
        event,
    )
