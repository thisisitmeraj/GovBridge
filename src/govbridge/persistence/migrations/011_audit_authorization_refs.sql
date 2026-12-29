ALTER TABLE audit_events
ADD COLUMN consent_id TEXT REFERENCES consents(id);

ALTER TABLE audit_events
ADD COLUMN approval_id TEXT REFERENCES approvals(id);

CREATE TRIGGER validate_audit_consent_reference
BEFORE INSERT ON audit_events
WHEN NEW.consent_id IS NOT NULL
    OR NEW.event_type IN (
        'CONSENT_GRANTED',
        'CONSENT_REVOKED'
    )
BEGIN
    SELECT CASE WHEN
        NEW.event_type NOT IN (
            'CONSENT_GRANTED',
            'CONSENT_REVOKED'
        )
        OR NEW.consent_id IS NULL
        OR NEW.approval_id IS NOT NULL
        OR NOT EXISTS (
            SELECT 1
            FROM consents AS c
            WHERE c.id = NEW.consent_id
              AND c.workflow_id = NEW.workflow_id
              AND c.revision = NEW.revision
              AND c.actor_id = NEW.actor_id
              AND (
                  (
                      NEW.event_type = 'CONSENT_GRANTED'
                      AND c.revoked_at IS NULL
                      AND c.granted_at <= NEW.occurred_at
                  )
                  OR (
                      NEW.event_type = 'CONSENT_REVOKED'
                      AND c.revoked_at IS NOT NULL
                      AND c.revoked_at <= NEW.occurred_at
                  )
              )
        )
    THEN RAISE(ABORT, 'Invalid audit consent reference')
    END;
END;

CREATE UNIQUE INDEX idx_audit_consent_event
ON audit_events(consent_id, event_type)
WHERE consent_id IS NOT NULL;