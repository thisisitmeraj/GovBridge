CREATE TABLE validation_results (
    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    step_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    evidence_json TEXT NOT NULL CHECK (
        json_valid(evidence_json)
        AND json_type(evidence_json) = 'array'
        AND json_array_length(evidence_json) > 0
    ),
    evidence_hash TEXT NOT NULL CHECK (
        length(evidence_hash) = 64
    ),
    validated_at INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK (
        outcome = 'LOCAL_HANDOFFS_VALIDATED'
    ),
    external_completion_verified INTEGER NOT NULL
        DEFAULT 0 CHECK (
            external_completion_verified = 0
        ),

    PRIMARY KEY (workflow_id, revision, step_id),

    FOREIGN KEY (workflow_id, revision, step_id)
        REFERENCES workflow_steps(
            workflow_id, revision, step_id
        ) ON DELETE RESTRICT
) STRICT;

CREATE TRIGGER validate_internal_result
BEFORE INSERT ON validation_results
WHEN NOT EXISTS (
    SELECT 1
    FROM workflow_steps AS s
    JOIN workflows AS w
      ON w.id = s.workflow_id
    WHERE s.workflow_id = NEW.workflow_id
      AND s.revision = NEW.revision
      AND s.step_id = NEW.step_id
      AND s.kind = 'validation'
      AND s.requires_approval = 0
      AND s.state = 'RUNNING'
      AND w.owner_id = NEW.actor_id
      AND w.state = 'EXECUTING'
      AND s.revision = (
          SELECT MAX(revision)
          FROM workflow_revisions
          WHERE workflow_id = s.workflow_id
      )
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid validation result');
END;

CREATE TRIGGER immutable_validation_result
BEFORE UPDATE ON validation_results
BEGIN
    SELECT RAISE(ABORT, 'Validation result is immutable');
END;

CREATE TRIGGER prevent_validation_replacement
BEFORE INSERT ON validation_results
WHEN EXISTS (
    SELECT 1 FROM validation_results
    WHERE workflow_id = NEW.workflow_id
      AND revision = NEW.revision
      AND step_id = NEW.step_id
)
BEGIN
    SELECT RAISE(ABORT, 'Validation result already exists');
END;

CREATE TRIGGER prevent_validation_deletion
BEFORE DELETE ON validation_results
BEGIN
    SELECT RAISE(ABORT, 'Validation result deletion disabled');
END;