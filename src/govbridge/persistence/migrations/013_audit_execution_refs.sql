CREATE TRIGGER validate_audit_execution_event
BEFORE INSERT ON audit_events
WHEN NEW.event_type IN (
    'OPERATION_CLAIMED',
    'DISPATCH_STARTED',
    'HANDOFF_PREPARED',
    'RECONCILIATION_REQUIRED'
)
BEGIN
    SELECT CASE WHEN
        NEW.attempt_id IS NULL
        OR NEW.step_id IS NULL
        OR NEW.mode IS NOT 'ASSISTED'
        OR NEW.actor_kind IS NOT 'SYSTEM'
        OR NEW.actor_id IS NOT 'govbridge'
        OR NEW.approval_id IS NOT NULL
        OR NEW.consent_id IS NOT NULL
        OR NOT EXISTS (
            SELECT 1
            FROM execution_attempts AS e
            JOIN workflows AS w
              ON w.id = e.workflow_id
            JOIN workflow_steps AS s
              ON s.workflow_id = e.workflow_id
             AND s.revision = e.revision
             AND s.step_id = e.step_id
            WHERE e.id = NEW.attempt_id
              AND e.workflow_id = NEW.workflow_id
              AND e.revision = NEW.revision
              AND e.step_id = NEW.step_id
              AND e.actor_id = w.owner_id
              AND s.kind = 'provider'
              AND e.updated_at <= NEW.occurred_at
              AND (
                  (
                      NEW.event_type = 'OPERATION_CLAIMED'
                      AND e.state = 'CLAIMED'
                      AND s.state = 'RUNNING'
                      AND NEW.previous_state IS NULL
                      AND NEW.next_state IS 'CLAIMED'
                      AND NEW.outcome IS 'RECORDED'
                      AND NEW.reason_code IS 'CLAIM_ACCEPTED'
                  )
                  OR (
                      NEW.event_type = 'DISPATCH_STARTED'
                      AND e.state = 'DISPATCHING'
                      AND s.state = 'RUNNING'
                      AND NEW.previous_state IS 'CLAIMED'
                      AND NEW.next_state IS 'DISPATCHING'
                      AND NEW.outcome IS 'RECORDED'
                      AND NEW.reason_code IS 'DISPATCH_AUTHORIZED'
                  )
                  OR (
                      NEW.event_type = 'HANDOFF_PREPARED'
                      AND e.state = 'AWAITING_USER'
                      AND s.state = 'AWAITING_USER'
                      AND e.outcome_code = 'HANDOFF_PREPARED'
                      AND NEW.previous_state IS 'DISPATCHING'
                      AND NEW.next_state IS 'AWAITING_USER'
                      AND NEW.outcome IS 'AWAITING_USER'
                      AND NEW.reason_code IS 'HANDOFF_PREPARED'
                      AND EXISTS (
                          SELECT 1
                          FROM execution_evidence AS evidence
                          WHERE evidence.attempt_id = e.id
                            AND evidence.external_completion_verified = 0
                            AND evidence.recorded_at <= NEW.occurred_at
                      )
                  )
                  OR (
                      NEW.event_type = 'RECONCILIATION_REQUIRED'
                      AND e.state = 'RECONCILIATION_REQUIRED'
                      AND s.state = 'RECONCILIATION_REQUIRED'
                      AND e.outcome_code = 'ADAPTER_OUTCOME_UNKNOWN'
                      AND NEW.previous_state IS 'DISPATCHING'
                      AND NEW.next_state IS 'RECONCILIATION_REQUIRED'
                      AND NEW.outcome IS 'RECONCILIATION_REQUIRED'
                      AND NEW.reason_code IS 'ADAPTER_OUTCOME_UNKNOWN'
                  )
              )
        )
    THEN RAISE(ABORT, 'Invalid execution audit event')
    END;
END;

CREATE UNIQUE INDEX idx_audit_execution_event
ON audit_events(attempt_id, event_type)
WHERE event_type IN (
    'OPERATION_CLAIMED',
    'DISPATCH_STARTED',
    'HANDOFF_PREPARED',
    'RECONCILIATION_REQUIRED'
);