CREATE TRIGGER validate_audit_approval_reference
BEFORE INSERT ON audit_events
WHEN NEW.approval_id IS NOT NULL
    OR NEW.event_type IN (
        'APPROVAL_GRANTED',
        'APPROVAL_REVOKED'
    )
BEGIN
    SELECT CASE WHEN
        NEW.event_type NOT IN (
            'APPROVAL_GRANTED',
            'APPROVAL_REVOKED'
        )
        OR NEW.approval_id IS NULL
        OR NEW.consent_id IS NOT NULL
        OR NOT EXISTS (
            SELECT 1
            FROM approvals AS a
            WHERE a.id = NEW.approval_id
              AND a.workflow_id = NEW.workflow_id
              AND a.revision = NEW.revision
              AND a.step_id = NEW.step_id
              AND a.actor_id = NEW.actor_id
              AND a.consumed_at IS NULL
              AND (
                  (
                      NEW.event_type = 'APPROVAL_GRANTED'
                      AND a.revoked_at IS NULL
                      AND a.granted_at <= NEW.occurred_at
                  )
                  OR (
                      NEW.event_type = 'APPROVAL_REVOKED'
                      AND a.revoked_at IS NOT NULL
                      AND a.revoked_at <= NEW.occurred_at
                  )
              )
        )
    THEN RAISE(ABORT, 'Invalid audit approval reference')
    END;
END;

CREATE UNIQUE INDEX idx_audit_approval_event
ON audit_events(approval_id, event_type)
WHERE approval_id IS NOT NULL;