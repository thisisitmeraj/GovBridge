CREATE TRIGGER validate_audit_sequence
AFTER INSERT ON audit_events
WHEN NEW.sequence <= 0
BEGIN
    SELECT RAISE(ABORT, 'Invalid audit sequence');
END;


CREATE TRIGGER validate_audit_event_identity
BEFORE INSERT ON audit_events
WHEN
    length(NEW.actor_id) NOT BETWEEN 1 AND 128
    OR (
        NEW.actor_kind = 'SYSTEM'
        AND NEW.actor_id IS NOT 'govbridge'
    )
    OR (
        NEW.event_type,
        NEW.actor_kind,
        NEW.reason_code,
        NEW.outcome
    ) NOT IN (
        ('WORKFLOW_CREATED', 'CITIZEN',
         'WORKFLOW_VALIDATED', 'RECORDED'),

        ('WORKFLOW_TRANSITION', 'SYSTEM',
         'STATE_CHANGED', 'RECORDED'),

        ('STEP_TRANSITION', 'SYSTEM',
         'STATE_CHANGED', 'RECORDED'),

        ('CONSENT_GRANTED', 'CITIZEN',
         'CONSENT_RECORDED', 'RECORDED'),

        ('CONSENT_REVOKED', 'CITIZEN',
         'CONSENT_WITHDRAWN', 'RECORDED'),

        ('APPROVAL_GRANTED', 'CITIZEN',
         'APPROVAL_RECORDED', 'RECORDED'),

        ('APPROVAL_REVOKED', 'CITIZEN',
         'APPROVAL_WITHDRAWN', 'RECORDED'),

        ('AUTHORIZATION_DENIED', 'SYSTEM',
         'AUTHORIZATION_REJECTED', 'DENIED'),

        ('OPERATION_CLAIMED', 'SYSTEM',
         'CLAIM_ACCEPTED', 'RECORDED'),

        ('DISPATCH_STARTED', 'SYSTEM',
         'DISPATCH_AUTHORIZED', 'RECORDED'),

        ('HANDOFF_PREPARED', 'SYSTEM',
         'HANDOFF_PREPARED', 'AWAITING_USER'),

        ('HANDOFF_ACKNOWLEDGED', 'CITIZEN',
         'HANDOFF_REVIEWED', 'RECORDED'),

        ('RECONCILIATION_REQUIRED', 'SYSTEM',
         'ADAPTER_OUTCOME_UNKNOWN',
         'RECONCILIATION_REQUIRED'),

        ('VALIDATION_COMPLETED', 'SYSTEM',
         'LOCAL_HANDOFFS_VALIDATED', 'LOCAL_COMPLETED'),

        ('REVIEW_CONFIRMED', 'CITIZEN',
         'LOCAL_REVIEW_CONFIRMED', 'LOCAL_COMPLETED'),

        ('WORKFLOW_FINALIZED', 'SYSTEM',
         'LOCAL_WORKFLOW_COMPLETED', 'LOCAL_COMPLETED')
    )
BEGIN
    SELECT RAISE(ABORT, 'Invalid audit event identity');
END;


CREATE TRIGGER validate_audit_creation
BEFORE INSERT ON audit_events
WHEN NEW.event_type = 'WORKFLOW_CREATED'
BEGIN
    SELECT CASE WHEN
        NEW.revision != 1
        OR NEW.previous_state IS NOT NULL
        OR NEW.next_state IS NOT 'VALIDATED'
        OR NEW.step_id IS NOT NULL
        OR NEW.attempt_id IS NOT NULL
        OR NEW.consent_id IS NOT NULL
        OR NEW.approval_id IS NOT NULL
        OR NEW.mode IS NOT NULL
        OR NOT EXISTS (
            SELECT 1
            FROM workflows
            WHERE id = NEW.workflow_id
              AND state = 'VALIDATED'
              AND owner_id = NEW.actor_id
        )
        OR EXISTS (
            SELECT 1
            FROM audit_events
            WHERE workflow_id = NEW.workflow_id
              AND event_type = 'WORKFLOW_CREATED'
        )
    THEN RAISE(ABORT, 'Invalid workflow creation audit')
    END;
END;


CREATE TRIGGER validate_audit_denial
BEFORE INSERT ON audit_events
WHEN NEW.event_type = 'AUTHORIZATION_DENIED'
BEGIN
    SELECT CASE WHEN
        NEW.previous_state IS NOT NULL
        OR NEW.next_state IS NOT NULL
        OR NEW.attempt_id IS NOT NULL
        OR NEW.consent_id IS NOT NULL
        OR NEW.approval_id IS NOT NULL
        OR (
            NEW.mode IS NOT NULL
            AND NEW.mode IS NOT 'ASSISTED'
        )
    THEN RAISE(ABORT, 'Invalid denial audit event')
    END;
END;


CREATE TRIGGER validate_audit_authorization_metadata
BEFORE INSERT ON audit_events
WHEN NEW.event_type IN (
    'CONSENT_GRANTED',
    'CONSENT_REVOKED',
    'APPROVAL_GRANTED',
    'APPROVAL_REVOKED'
)
BEGIN
    SELECT CASE WHEN
        NEW.previous_state IS NOT NULL
        OR NEW.next_state IS NOT NULL
        OR NEW.mode IS NOT NULL
        OR NEW.attempt_id IS NOT NULL
        OR (
            NEW.event_type IN (
                'CONSENT_GRANTED',
                'CONSENT_REVOKED'
            )
            AND NEW.step_id IS NOT NULL
        )
        OR (
            NEW.event_type IN (
                'APPROVAL_GRANTED',
                'APPROVAL_REVOKED'
            )
            AND NEW.step_id IS NULL
        )
    THEN RAISE(ABORT, 'Invalid authorization audit metadata')
    END;
END;


CREATE TRIGGER validate_audit_generic_transition
BEFORE INSERT ON audit_events
WHEN NEW.event_type IN (
    'WORKFLOW_TRANSITION',
    'STEP_TRANSITION'
)
BEGIN
    SELECT CASE WHEN
        NEW.previous_state IS NULL
        OR NEW.next_state IS NULL
        OR NEW.previous_state = NEW.next_state
        OR NEW.attempt_id IS NOT NULL
        OR NEW.consent_id IS NOT NULL
        OR NEW.approval_id IS NOT NULL
        OR NEW.mode IS NOT NULL
        OR (
            NEW.event_type = 'WORKFLOW_TRANSITION'
            AND (
                NEW.step_id IS NOT NULL
                OR NOT EXISTS (
                    SELECT 1
                    FROM workflows
                    WHERE id = NEW.workflow_id
                      AND state = NEW.next_state
                )
            )
        )
        OR (
            NEW.event_type = 'STEP_TRANSITION'
            AND (
                NEW.step_id IS NULL
                OR NOT EXISTS (
                    SELECT 1
                    FROM workflow_steps
                    WHERE workflow_id = NEW.workflow_id
                      AND revision = NEW.revision
                      AND step_id = NEW.step_id
                      AND state = NEW.next_state
                )
            )
        )
    THEN RAISE(ABORT, 'Invalid transition audit event')
    END;
END;