CREATE TABLE workflow_steps (
    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    step_id TEXT NOT NULL,

    kind TEXT NOT NULL CHECK (
        kind IN ('provider', 'validation', 'review')
    ),

    state TEXT NOT NULL CHECK (
        state IN (
            'PENDING',
            'AWAITING_APPROVAL',
            'READY',
            'RUNNING',
            'AWAITING_USER',
            'COMPLETED',
            'FAILED',
            'BLOCKED',
            'CANCELLED',
            'RECONCILIATION_REQUIRED'
        )
    ),

    operation_json TEXT CHECK (
        operation_json IS NULL
        OR json_valid(operation_json)
    ),

    requires_approval INTEGER NOT NULL CHECK (
        requires_approval IN (0, 1)
    ),

    operation_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,

    PRIMARY KEY (workflow_id, revision, step_id),

    FOREIGN KEY (workflow_id, revision)
        REFERENCES workflow_revisions(workflow_id, revision)
        ON DELETE RESTRICT,

    CHECK (
        (kind = 'provider' AND operation_json IS NOT NULL)
        OR
        (kind != 'provider' AND operation_json IS NULL)
    ),

    CHECK (
        kind NOT IN ('provider', 'review')
        OR requires_approval = 1
    )
) STRICT;

CREATE TABLE step_dependencies (
    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    step_id TEXT NOT NULL,
    depends_on TEXT NOT NULL,

    PRIMARY KEY (
        workflow_id,
        revision,
        step_id,
        depends_on
    ),

    CHECK (step_id != depends_on),

    FOREIGN KEY (workflow_id, revision, step_id)
        REFERENCES workflow_steps(
            workflow_id, revision, step_id
        ) ON DELETE RESTRICT,

    FOREIGN KEY (workflow_id, revision, depends_on)
        REFERENCES workflow_steps(
            workflow_id, revision, step_id
        ) ON DELETE RESTRICT
) STRICT;

CREATE INDEX idx_steps_state
ON workflow_steps(workflow_id, revision, state);

CREATE TRIGGER immutable_step_contract
BEFORE UPDATE OF
    workflow_id,
    revision,
    step_id,
    kind,
    operation_json,
    requires_approval,
    operation_key,
    created_at
ON workflow_steps
BEGIN
    SELECT RAISE(ABORT, 'Step contract is immutable');
END;

CREATE TRIGGER immutable_dependency_update
BEFORE UPDATE ON step_dependencies
BEGIN
    SELECT RAISE(ABORT, 'Dependency is immutable');
END;

CREATE TRIGGER immutable_dependency_delete
BEFORE DELETE ON step_dependencies
BEGIN
    SELECT RAISE(ABORT, 'Dependency is immutable');
END;