CREATE TABLE handoff_acknowledgements (
    attempt_id TEXT PRIMARY KEY NOT NULL,
    actor_id TEXT NOT NULL,
    action_hash TEXT NOT NULL CHECK (
        length(action_hash) = 64
    ),
    acknowledged_at INTEGER NOT NULL,

    acknowledgement TEXT NOT NULL CHECK (
        acknowledgement = 'HANDOFF_REVIEWED'
    ),

    external_completion_verified INTEGER NOT NULL
        DEFAULT 0 CHECK (
            external_completion_verified = 0
        ),

    FOREIGN KEY (attempt_id)
        REFERENCES execution_evidence(attempt_id)
        ON DELETE RESTRICT
) STRICT;

CREATE TRIGGER validate_handoff_acknowledgement
BEFORE INSERT ON handoff_acknowledgements
WHEN NOT EXISTS (
    SELECT 1
    FROM execution_attempts AS e
    JOIN execution_evidence AS evidence
      ON evidence.attempt_id = e.id
    JOIN workflows AS w
      ON w.id = e.workflow_id
    JOIN workflow_steps AS s
      ON s.workflow_id = e.workflow_id
     AND s.revision = e.revision
     AND s.step_id = e.step_id
    WHERE e.id = NEW.attempt_id
      AND e.actor_id = NEW.actor_id
      AND w.owner_id = NEW.actor_id
      AND e.action_hash = NEW.action_hash
      AND e.state = 'AWAITING_USER'
      AND e.outcome_code = 'HANDOFF_PREPARED'
      AND s.state = 'AWAITING_USER'
      AND w.state IN ('EXECUTING', 'AWAITING_USER')
      AND evidence.external_completion_verified = 0
      AND NEW.acknowledged_at >= evidence.recorded_at
      AND e.revision = (
          SELECT MAX(revision)
          FROM workflow_revisions
          WHERE workflow_id = e.workflow_id
      )
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid handoff acknowledgement');
END;

CREATE TRIGGER immutable_handoff_acknowledgement
BEFORE UPDATE ON handoff_acknowledgements
BEGIN
    SELECT RAISE(ABORT, 'Acknowledgement is immutable');
END;

CREATE TRIGGER prevent_acknowledgement_replacement
BEFORE INSERT ON handoff_acknowledgements
WHEN EXISTS (
    SELECT 1
    FROM handoff_acknowledgements
    WHERE attempt_id = NEW.attempt_id
)
BEGIN
    SELECT RAISE(ABORT, 'Acknowledgement already exists');
END;

CREATE TRIGGER prevent_acknowledgement_deletion
BEFORE DELETE ON handoff_acknowledgements
BEGIN
    SELECT RAISE(ABORT, 'Acknowledgement deletion disabled');
END;