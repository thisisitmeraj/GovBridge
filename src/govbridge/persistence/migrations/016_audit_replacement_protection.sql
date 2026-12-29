CREATE TRIGGER prevent_audit_logical_replacement
BEFORE INSERT ON audit_events
WHEN EXISTS (
    SELECT 1
    FROM audit_events AS existing
    WHERE
        (
            NEW.consent_id IS NOT NULL
            AND existing.consent_id = NEW.consent_id
            AND existing.event_type = NEW.event_type
        )
        OR (
            NEW.approval_id IS NOT NULL
            AND existing.approval_id = NEW.approval_id
            AND existing.event_type = NEW.event_type
        )
        OR (
            NEW.event_type IN (
                'OPERATION_CLAIMED',
                'DISPATCH_STARTED',
                'HANDOFF_PREPARED',
                'RECONCILIATION_REQUIRED'
            )
            AND existing.attempt_id = NEW.attempt_id
            AND existing.event_type = NEW.event_type
        )
        OR (
            NEW.event_type = 'HANDOFF_ACKNOWLEDGED'
            AND existing.event_type = NEW.event_type
            AND existing.attempt_id = NEW.attempt_id
        )
        OR (
            NEW.event_type IN (
                'VALIDATION_COMPLETED',
                'REVIEW_CONFIRMED'
            )
            AND existing.event_type = NEW.event_type
            AND existing.workflow_id = NEW.workflow_id
            AND existing.revision = NEW.revision
            AND existing.step_id = NEW.step_id
        )
        OR (
            NEW.event_type = 'WORKFLOW_FINALIZED'
            AND existing.event_type = NEW.event_type
            AND existing.workflow_id = NEW.workflow_id
            AND existing.revision = NEW.revision
        )
)
BEGIN
    SELECT RAISE(
        ABORT,
        'Audit logical event already exists'
    );
END;