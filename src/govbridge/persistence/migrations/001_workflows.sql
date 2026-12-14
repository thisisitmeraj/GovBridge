CREATE TABLE workflows (
    id TEXT PRIMARY KEY NOT NULL,
    owner_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK (
        state IN (
            'PLANNED',
            'VALIDATED',
            'AWAITING_APPROVAL',
            'EXECUTING',
            'AWAITING_USER',
            'RECONCILIATION_REQUIRED',
            'COMPLETED',
            'FAILED',
            'CANCELLED',
            'REPLANNING'
        )
    ),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
) STRICT;

CREATE TABLE workflow_revisions (
    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    plan_json TEXT NOT NULL CHECK (json_valid(plan_json)),
    plan_hash TEXT NOT NULL CHECK (length(plan_hash) = 64),
    created_at TEXT NOT NULL,

    PRIMARY KEY (workflow_id, revision),

    FOREIGN KEY (workflow_id)
        REFERENCES workflows(id)
        ON DELETE RESTRICT
) STRICT;

CREATE INDEX idx_workflows_owner
ON workflows(owner_id);

CREATE TRIGGER immutable_revision_update
BEFORE UPDATE ON workflow_revisions
BEGIN
    SELECT RAISE(ABORT, 'Workflow revisions are immutable');
END;

CREATE TRIGGER immutable_revision_delete
BEFORE DELETE ON workflow_revisions
BEGIN
    SELECT RAISE(ABORT, 'Workflow revisions are immutable');
END;