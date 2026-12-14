CREATE TABLE execution_attempts (
    id TEXT PRIMARY KEY NOT NULL,

    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    step_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,

    operation_key TEXT NOT NULL UNIQUE,
    approval_id TEXT NOT NULL UNIQUE,

    action_hash TEXT NOT NULL CHECK (
        length(action_hash) = 64
    ),

    attempt_number INTEGER NOT NULL CHECK (
        attempt_number = 1
    ),

    state TEXT NOT NULL CHECK (
        state IN (
            'CLAIMED',
            'DISPATCHING',
            'AWAITING_USER',
            'SUCCEEDED',
            'FAILED',
            'RECONCILIATION_REQUIRED'
        )
    ),

    claimed_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,

    outcome_code TEXT,
    reconciliation_ref TEXT,

    CHECK (updated_at >= claimed_at),

    FOREIGN KEY (workflow_id, revision, step_id)
        REFERENCES workflow_steps(
            workflow_id, revision, step_id
        ) ON DELETE RESTRICT,

    FOREIGN KEY (approval_id)
        REFERENCES approvals(id)
        ON DELETE RESTRICT,

    UNIQUE (workflow_id, revision, step_id)
) STRICT;

CREATE INDEX idx_attempts_state
ON execution_attempts(workflow_id, revision, state);

CREATE TRIGGER validate_attempt_claim
BEFORE INSERT ON execution_attempts
WHEN NEW.state != 'CLAIMED'
OR NOT EXISTS (
    SELECT 1
    FROM approvals AS a
    JOIN workflow_steps AS s
      ON s.workflow_id = a.workflow_id
     AND s.revision = a.revision
     AND s.step_id = a.step_id
    JOIN workflows AS w
      ON w.id = a.workflow_id
    WHERE a.id = NEW.approval_id
      AND a.workflow_id = NEW.workflow_id
      AND a.revision = NEW.revision
      AND a.step_id = NEW.step_id
      AND a.actor_id = NEW.actor_id
      AND w.owner_id = NEW.actor_id
      AND a.action_hash = NEW.action_hash
      AND s.operation_key = NEW.operation_key
      AND s.kind = 'provider'
      AND s.requires_approval = 1
      AND s.state = 'RUNNING'
      AND w.state = 'EXECUTING'
      AND a.revoked_at IS NULL
      AND a.consumed_at = NEW.claimed_at
      AND a.granted_at <= NEW.claimed_at
      AND a.expires_at > NEW.claimed_at
      AND NEW.revision = (
          SELECT MAX(revision)
          FROM workflow_revisions
          WHERE workflow_id = NEW.workflow_id
      )
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid execution claim');
END;

CREATE TRIGGER immutable_attempt_identity
BEFORE UPDATE OF
    id, workflow_id, revision, step_id,
    actor_id, operation_key, approval_id,
    action_hash, attempt_number, claimed_at
ON execution_attempts
BEGIN
    SELECT RAISE(ABORT, 'Attempt identity is immutable');
END;

CREATE TRIGGER prevent_attempt_replacement
BEFORE INSERT ON execution_attempts
WHEN EXISTS (
    SELECT 1 FROM execution_attempts
    WHERE id = NEW.id
       OR operation_key = NEW.operation_key
       OR approval_id = NEW.approval_id
       OR (
           workflow_id = NEW.workflow_id
           AND revision = NEW.revision
           AND step_id = NEW.step_id
       )
)
BEGIN
    SELECT RAISE(ABORT, 'Execution claim already exists');
END;

CREATE TRIGGER prevent_attempt_delete
BEFORE DELETE ON execution_attempts
BEGIN
    SELECT RAISE(ABORT, 'Execution attempt deletion disabled');
END;