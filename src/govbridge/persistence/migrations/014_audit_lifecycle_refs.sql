CREATE TRIGGER validate_audit_acknowledgement
BEFORE INSERT ON audit_events
WHEN NEW.event_type = 'HANDOFF_ACKNOWLEDGED'
BEGIN
    SELECT CASE WHEN
        NEW.attempt_id IS NULL
        OR NEW.step_id IS NULL
        OR NEW.actor_kind IS NOT 'CITIZEN'
        OR NEW.mode IS NOT 'ASSISTED'
        OR NEW.previous_state IS NOT NULL
        OR NEW.next_state IS NOT NULL
        OR NEW.outcome IS NOT 'RECORDED'
        OR NEW.reason_code IS NOT 'HANDOFF_REVIEWED'
        OR NEW.approval_id IS NOT NULL
        OR NEW.consent_id IS NOT NULL
        OR NOT EXISTS (
            SELECT 1
            FROM handoff_acknowledgements AS h
            JOIN execution_attempts AS e
              ON e.id = h.attempt_id
            JOIN workflows AS w
              ON w.id = e.workflow_id
            JOIN workflow_steps AS s
              ON s.workflow_id = e.workflow_id
             AND s.revision = e.revision
             AND s.step_id = e.step_id
            WHERE h.attempt_id = NEW.attempt_id
              AND e.workflow_id = NEW.workflow_id
              AND e.revision = NEW.revision
              AND e.step_id = NEW.step_id
              AND h.actor_id = NEW.actor_id
              AND e.actor_id = NEW.actor_id
              AND w.owner_id = NEW.actor_id
              AND h.action_hash = e.action_hash
              AND h.acknowledgement = 'HANDOFF_REVIEWED'
              AND h.external_completion_verified = 0
              AND h.acknowledged_at <= NEW.occurred_at
              AND e.state = 'AWAITING_USER'
              AND e.outcome_code = 'HANDOFF_PREPARED'
              AND s.state = 'AWAITING_USER'
              AND w.state IN ('EXECUTING', 'AWAITING_USER')
        )
    THEN RAISE(ABORT, 'Invalid acknowledgement audit event')
    END;
END;

CREATE TRIGGER validate_audit_local_step
BEFORE INSERT ON audit_events
WHEN NEW.event_type IN (
    'VALIDATION_COMPLETED',
    'REVIEW_CONFIRMED'
)
BEGIN
    SELECT CASE WHEN
        NEW.step_id IS NULL
        OR NEW.attempt_id IS NOT NULL
        OR NEW.approval_id IS NOT NULL
        OR NEW.consent_id IS NOT NULL
        OR NEW.mode IS NOT NULL
        OR NEW.previous_state IS NOT 'RUNNING'
        OR NEW.next_state IS NOT 'COMPLETED'
        OR NEW.outcome IS NOT 'LOCAL_COMPLETED'
        OR NOT EXISTS (
            SELECT 1
            FROM workflow_steps AS s
            JOIN workflows AS w
              ON w.id = s.workflow_id
            WHERE s.workflow_id = NEW.workflow_id
              AND s.revision = NEW.revision
              AND s.step_id = NEW.step_id
              AND s.state = 'COMPLETED'
              AND w.state = 'EXECUTING'
              AND (
                  (
                      NEW.event_type = 'VALIDATION_COMPLETED'
                      AND NEW.actor_kind IS 'SYSTEM'
                      AND NEW.actor_id IS 'govbridge'
                      AND NEW.reason_code IS 'LOCAL_HANDOFFS_VALIDATED'
                      AND s.kind = 'validation'
                      AND EXISTS (
                          SELECT 1
                          FROM validation_results AS v
                          WHERE v.workflow_id = s.workflow_id
                            AND v.revision = s.revision
                            AND v.step_id = s.step_id
                            AND v.actor_id = w.owner_id
                            AND v.external_completion_verified = 0
                            AND v.outcome = 'LOCAL_HANDOFFS_VALIDATED'
                            AND v.validated_at <= NEW.occurred_at
                      )
                  )
                  OR (
                      NEW.event_type = 'REVIEW_CONFIRMED'
                      AND NEW.actor_kind IS 'CITIZEN'
                      AND NEW.actor_id = w.owner_id
                      AND NEW.reason_code IS 'LOCAL_REVIEW_CONFIRMED'
                      AND s.kind = 'review'
                      AND EXISTS (
                          SELECT 1
                          FROM citizen_reviews AS r
                          WHERE r.workflow_id = s.workflow_id
                            AND r.revision = s.revision
                            AND r.step_id = s.step_id
                            AND r.actor_id = w.owner_id
                            AND r.external_completion_verified = 0
                            AND r.outcome = 'LOCAL_REVIEW_CONFIRMED'
                            AND r.confirmed_at <= NEW.occurred_at
                      )
                  )
              )
        )
    THEN RAISE(ABORT, 'Invalid local step audit event')
    END;
END;

CREATE TRIGGER validate_audit_finalization
BEFORE INSERT ON audit_events
WHEN NEW.event_type = 'WORKFLOW_FINALIZED'
BEGIN
    SELECT CASE WHEN
        NEW.step_id IS NOT NULL
        OR NEW.attempt_id IS NOT NULL
        OR NEW.approval_id IS NOT NULL
        OR NEW.consent_id IS NOT NULL
        OR NEW.mode IS NOT NULL
        OR NEW.actor_kind IS NOT 'SYSTEM'
        OR NEW.actor_id IS NOT 'govbridge'
        OR NEW.previous_state IS NOT 'EXECUTING'
        OR NEW.next_state IS NOT 'COMPLETED'
        OR NEW.outcome IS NOT 'LOCAL_COMPLETED'
        OR NEW.reason_code IS NOT 'LOCAL_WORKFLOW_COMPLETED'
        OR NOT EXISTS (
            SELECT 1
            FROM workflows AS w
            JOIN citizen_reviews AS r
              ON r.workflow_id = w.id
            JOIN workflow_steps AS s
              ON s.workflow_id = r.workflow_id
             AND s.revision = r.revision
             AND s.step_id = r.step_id
            WHERE w.id = NEW.workflow_id
              AND w.state = 'COMPLETED'
              AND r.revision = NEW.revision
              AND r.actor_id = w.owner_id
              AND r.external_completion_verified = 0
              AND r.outcome = 'LOCAL_REVIEW_CONFIRMED'
              AND r.confirmed_at <= NEW.occurred_at
              AND s.kind = 'review'
              AND s.state = 'COMPLETED'
        )
        OR EXISTS (
            SELECT 1
            FROM execution_attempts AS e
            WHERE e.workflow_id = NEW.workflow_id
              AND e.revision = NEW.revision
              AND e.state != 'AWAITING_USER'
        )
    THEN RAISE(ABORT, 'Invalid finalization audit event')
    END;
END;

CREATE TRIGGER validate_audit_lifecycle_revision
BEFORE INSERT ON audit_events
WHEN NEW.event_type IN (
    'HANDOFF_ACKNOWLEDGED',
    'VALIDATION_COMPLETED',
    'REVIEW_CONFIRMED',
    'WORKFLOW_FINALIZED'
)
AND NEW.revision IS NOT (
    SELECT MAX(revision)
    FROM workflow_revisions
    WHERE workflow_id = NEW.workflow_id
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid lifecycle audit revision');
END;

CREATE UNIQUE INDEX idx_audit_acknowledgement
ON audit_events(attempt_id)
WHERE event_type = 'HANDOFF_ACKNOWLEDGED';

CREATE UNIQUE INDEX idx_audit_local_step
ON audit_events(workflow_id, revision, step_id, event_type)
WHERE event_type IN (
    'VALIDATION_COMPLETED',
    'REVIEW_CONFIRMED'
);

CREATE UNIQUE INDEX idx_audit_finalization
ON audit_events(workflow_id, revision)
WHERE event_type = 'WORKFLOW_FINALIZED';