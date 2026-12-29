CREATE TABLE execution_evidence (
    attempt_id TEXT PRIMARY KEY NOT NULL,

    handoff_url TEXT NOT NULL CHECK (
        handoff_url LIKE 'https://%'
    ),

    provenance TEXT NOT NULL CHECK (
        provenance = 'LOCAL_CAPABILITY_REGISTRY'
    ),

    external_completion_verified INTEGER NOT NULL
        DEFAULT 0 CHECK (
            external_completion_verified = 0
        ),

    recorded_at INTEGER NOT NULL,

    FOREIGN KEY (attempt_id)
        REFERENCES execution_attempts(id)
        ON DELETE RESTRICT
) STRICT;

CREATE TRIGGER validate_execution_evidence
BEFORE INSERT ON execution_evidence
WHEN NOT EXISTS (
    SELECT 1
    FROM execution_attempts
    WHERE id = NEW.attempt_id
      AND state = 'AWAITING_USER'
      AND outcome_code = 'HANDOFF_PREPARED'
      AND NEW.recorded_at >= claimed_at
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid execution evidence');
END;

CREATE TRIGGER immutable_execution_evidence
BEFORE UPDATE ON execution_evidence
BEGIN
    SELECT RAISE(ABORT, 'Execution evidence is immutable');
END;

CREATE TRIGGER prevent_evidence_replacement
BEFORE INSERT ON execution_evidence
WHEN EXISTS (
    SELECT 1 FROM execution_evidence
    WHERE attempt_id = NEW.attempt_id
)
BEGIN
    SELECT RAISE(ABORT, 'Execution evidence already exists');
END;

CREATE TRIGGER prevent_evidence_deletion
BEFORE DELETE ON execution_evidence
BEGIN
    SELECT RAISE(ABORT, 'Execution evidence deletion disabled');
END;

CREATE TRIGGER immutable_recorded_outcome
BEFORE UPDATE OF outcome_code ON execution_attempts
WHEN OLD.outcome_code IS NOT NULL
 AND NEW.outcome_code IS NOT OLD.outcome_code
BEGIN
    SELECT RAISE(ABORT, 'Recorded outcome is immutable');
END;