CREATE TABLE consents (
    id TEXT PRIMARY KEY NOT NULL,
    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    actor_id TEXT NOT NULL,

    issuer TEXT NOT NULL,
    recipient TEXT NOT NULL,
    purpose TEXT NOT NULL,

    fields_json TEXT NOT NULL CHECK (
        json_valid(fields_json)
        AND json_type(fields_json) = 'array'
        AND json_array_length(fields_json) > 0
    ),

    granted_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at INTEGER,

    CHECK (expires_at > granted_at),
    CHECK (
        revoked_at IS NULL
        OR revoked_at >= granted_at
    ),

    FOREIGN KEY (workflow_id, revision)
        REFERENCES workflow_revisions(workflow_id, revision)
        ON DELETE RESTRICT
) STRICT;

CREATE TABLE approvals (
    id TEXT PRIMARY KEY NOT NULL,
    workflow_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    step_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,

    plan_hash TEXT NOT NULL CHECK (
        length(plan_hash) = 64
    ),

    action_hash TEXT NOT NULL CHECK (
        length(action_hash) = 64
    ),

    action_json TEXT NOT NULL CHECK (
        json_valid(action_json)
        AND json_type(action_json) = 'object'
    ),

    granted_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at INTEGER,
    consumed_at INTEGER,

    CHECK (expires_at > granted_at),

    CHECK (
        revoked_at IS NULL
        OR revoked_at >= granted_at
    ),

    CHECK (
        consumed_at IS NULL
        OR (
            consumed_at >= granted_at
            AND consumed_at < expires_at
        )
    ),

    FOREIGN KEY (workflow_id, revision, step_id)
        REFERENCES workflow_steps(
            workflow_id, revision, step_id
        ) ON DELETE RESTRICT
) STRICT;

CREATE INDEX idx_consents_scope
ON consents(workflow_id, revision, actor_id);

CREATE INDEX idx_approvals_scope
ON approvals(workflow_id, revision, step_id, actor_id);

CREATE TRIGGER immutable_consent_scope
BEFORE UPDATE OF
    id, workflow_id, revision, actor_id,
    issuer, recipient, purpose, fields_json,
    granted_at, expires_at
ON consents
BEGIN
    SELECT RAISE(ABORT, 'Consent scope is immutable');
END;

CREATE TRIGGER immutable_approval_scope
BEFORE UPDATE OF
    id, workflow_id, revision, step_id,
    actor_id, plan_hash, action_hash,
    action_json, granted_at, expires_at
ON approvals
BEGIN
    SELECT RAISE(ABORT, 'Approval scope is immutable');
END;

CREATE TRIGGER irreversible_consent_revocation
BEFORE UPDATE OF revoked_at ON consents
WHEN OLD.revoked_at IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Consent already revoked');
END;

CREATE TRIGGER irreversible_approval_revocation
BEFORE UPDATE OF revoked_at ON approvals
WHEN OLD.revoked_at IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Approval already revoked');
END;

CREATE TRIGGER irreversible_approval_consumption
BEFORE UPDATE OF consumed_at ON approvals
WHEN OLD.consumed_at IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Approval already consumed');
END;

CREATE TRIGGER reject_revoked_approval_consumption
BEFORE UPDATE OF consumed_at ON approvals
WHEN NEW.consumed_at IS NOT NULL
AND NEW.revoked_at IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Approval revoked');
END;

CREATE TRIGGER prevent_consent_replacement
BEFORE INSERT ON consents
WHEN EXISTS (
    SELECT 1 FROM consents WHERE id = NEW.id
)
BEGIN
    SELECT RAISE(ABORT, 'Consent already exists');
END;

CREATE TRIGGER prevent_approval_replacement
BEFORE INSERT ON approvals
WHEN EXISTS (
    SELECT 1 FROM approvals WHERE id = NEW.id
)
BEGIN
    SELECT RAISE(ABORT, 'Approval already exists');
END;

CREATE TRIGGER prevent_consent_delete
BEFORE DELETE ON consents
BEGIN
    SELECT RAISE(ABORT, 'Consent deletion disabled');
END;

CREATE TRIGGER prevent_approval_delete
BEFORE DELETE ON approvals
BEGIN
    SELECT RAISE(ABORT, 'Approval deletion disabled');
END;