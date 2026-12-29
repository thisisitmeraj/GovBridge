CREATE TABLE citizen_reviews (
    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    step_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,

    review_json TEXT NOT NULL CHECK (
        json_valid(review_json)
        AND json_type(review_json) = 'object'
    ),

    review_hash TEXT NOT NULL CHECK (
        length(review_hash) = 64
    ),

    confirmed_at INTEGER NOT NULL,

    outcome TEXT NOT NULL CHECK (
        outcome = 'LOCAL_REVIEW_CONFIRMED'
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


CREATE TRIGGER validate_citizen_review
BEFORE INSERT ON citizen_reviews
WHEN NOT EXISTS (
    SELECT 1
    FROM workflow_steps AS s
    JOIN workflows AS w
      ON w.id = s.workflow_id
    WHERE s.workflow_id = NEW.workflow_id
      AND s.revision = NEW.revision
      AND s.step_id = NEW.step_id
      AND s.kind = 'review'
      AND s.requires_approval = 1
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
    SELECT RAISE(ABORT, 'Invalid citizen review');
END;


CREATE TRIGGER require_review_dependencies
BEFORE INSERT ON citizen_reviews
WHEN NOT EXISTS (
    SELECT 1
    FROM step_dependencies AS d
    WHERE d.workflow_id = NEW.workflow_id
      AND d.revision = NEW.revision
      AND d.step_id = NEW.step_id
)
OR EXISTS (
    SELECT 1
    FROM step_dependencies AS d
    JOIN workflow_steps AS s
      ON s.workflow_id = d.workflow_id
     AND s.revision = d.revision
     AND s.step_id = d.depends_on
    LEFT JOIN validation_results AS v
      ON v.workflow_id = s.workflow_id
     AND v.revision = s.revision
     AND v.step_id = s.step_id
    WHERE d.workflow_id = NEW.workflow_id
      AND d.revision = NEW.revision
      AND d.step_id = NEW.step_id
      AND (
          s.kind != 'validation'
          OR s.state != 'COMPLETED'
          OR v.step_id IS NULL
          OR v.actor_id != NEW.actor_id
          OR v.external_completion_verified != 0
          OR v.validated_at > NEW.confirmed_at
      )
)
BEGIN
    SELECT RAISE(ABORT, 'Review dependencies incomplete');
END;


CREATE TRIGGER immutable_citizen_review
BEFORE UPDATE ON citizen_reviews
BEGIN
    SELECT RAISE(ABORT, 'Citizen review is immutable');
END;


CREATE TRIGGER prevent_review_replacement
BEFORE INSERT ON citizen_reviews
WHEN EXISTS (
    SELECT 1 FROM citizen_reviews
    WHERE workflow_id = NEW.workflow_id
      AND revision = NEW.revision
      AND step_id = NEW.step_id
)
BEGIN
    SELECT RAISE(ABORT, 'Citizen review already exists');
END;


CREATE TRIGGER prevent_review_deletion
BEFORE DELETE ON citizen_reviews
BEGIN
    SELECT RAISE(ABORT, 'Citizen review deletion disabled');
END;