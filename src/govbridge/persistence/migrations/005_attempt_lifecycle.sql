CREATE TRIGGER validate_attempt_transition
BEFORE UPDATE OF state ON execution_attempts
WHEN NOT (
    (OLD.state = 'CLAIMED'
        AND NEW.state IN ('DISPATCHING', 'FAILED'))

    OR

    (OLD.state = 'DISPATCHING'
        AND NEW.state IN (
            'AWAITING_USER',
            'FAILED',
            'RECONCILIATION_REQUIRED'
        ))
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid attempt transition');
END;

CREATE TRIGGER validate_attempt_timestamp
BEFORE UPDATE OF updated_at ON execution_attempts
WHEN NEW.updated_at < OLD.updated_at
BEGIN
    SELECT RAISE(ABORT, 'Attempt timestamp cannot move backward');
END;