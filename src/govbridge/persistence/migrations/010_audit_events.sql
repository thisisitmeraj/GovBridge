CREATE TABLE audit_events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,

    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    step_id TEXT,
    attempt_id TEXT,

    actor_id TEXT NOT NULL,

    actor_kind TEXT NOT NULL CHECK (
        actor_kind IN ('CITIZEN', 'SYSTEM', 'AGENT')
    ),

    event_type TEXT NOT NULL CHECK (
        event_type IN (
            'WORKFLOW_CREATED',
            'WORKFLOW_TRANSITION',
            'STEP_TRANSITION',
            'CONSENT_GRANTED',
            'CONSENT_REVOKED',
            'APPROVAL_GRANTED',
            'APPROVAL_REVOKED',
            'AUTHORIZATION_DENIED',
            'OPERATION_CLAIMED',
            'DISPATCH_STARTED',
            'HANDOFF_PREPARED',
            'HANDOFF_ACKNOWLEDGED',
            'RECONCILIATION_REQUIRED',
            'VALIDATION_COMPLETED',
            'REVIEW_CONFIRMED',
            'WORKFLOW_FINALIZED'
        )
    ),

    occurred_at INTEGER NOT NULL CHECK (
        occurred_at >= 0
    ),

    previous_state TEXT,
    next_state TEXT,

    mode TEXT CHECK (
        mode IN (
            'LIVE',
            'SANDBOX',
            'ASSISTED',
            'MOCK',
            'UNAVAILABLE'
        )
    ),

    outcome TEXT NOT NULL CHECK (
        outcome IN (
            'RECORDED',
            'DENIED',
            'FAILED',
            'AWAITING_USER',
            'RECONCILIATION_REQUIRED',
            'LOCAL_COMPLETED'
        )
    ),

    reason_code TEXT NOT NULL CHECK (
        length(reason_code) BETWEEN 1 AND 64
        AND reason_code NOT GLOB '*[^A-Z0-9_]*'
    ),

    CHECK (
        length(event_id) = 32
        AND event_id NOT GLOB '*[^a-f0-9]*'
    ),

    CHECK (
        attempt_id IS NULL OR step_id IS NOT NULL
    ),

    CHECK (
        previous_state IS NULL
        OR length(previous_state) BETWEEN 1 AND 32
    ),

    CHECK (
        next_state IS NULL
        OR length(next_state) BETWEEN 1 AND 32
    ),

    FOREIGN KEY (workflow_id, revision)
        REFERENCES workflow_revisions(
            workflow_id, revision
        ) ON DELETE RESTRICT,

    FOREIGN KEY (workflow_id, revision, step_id)
        REFERENCES workflow_steps(
            workflow_id, revision, step_id
        ) ON DELETE RESTRICT,

    FOREIGN KEY (attempt_id)
        REFERENCES execution_attempts(id)
        ON DELETE RESTRICT
) STRICT;


CREATE INDEX idx_audit_workflow_sequence
ON audit_events(workflow_id, sequence);


CREATE INDEX idx_audit_step_sequence
ON audit_events(
    workflow_id, revision, step_id, sequence
);


CREATE TRIGGER validate_audit_actor
BEFORE INSERT ON audit_events
WHEN NEW.actor_kind = 'CITIZEN'
AND NOT EXISTS (
    SELECT 1
    FROM workflows
    WHERE id = NEW.workflow_id
      AND owner_id = NEW.actor_id
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid audit actor');
END;


CREATE TRIGGER validate_audit_attempt
BEFORE INSERT ON audit_events
WHEN NEW.attempt_id IS NOT NULL
AND NOT EXISTS (
    SELECT 1
    FROM execution_attempts
    WHERE id = NEW.attempt_id
      AND workflow_id = NEW.workflow_id
      AND revision = NEW.revision
      AND step_id = NEW.step_id
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid audit attempt');
END;


CREATE TRIGGER immutable_audit_event
BEFORE UPDATE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'Audit event is immutable');
END;


CREATE TRIGGER prevent_audit_deletion
BEFORE DELETE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'Audit deletion disabled');
END;


CREATE TRIGGER prevent_audit_replacement
BEFORE INSERT ON audit_events
WHEN EXISTS (
    SELECT 1
    FROM audit_events
    WHERE event_id = NEW.event_id
       OR sequence = NEW.sequence
)
BEGIN
    SELECT RAISE(ABORT, 'Audit event already exists');
END;