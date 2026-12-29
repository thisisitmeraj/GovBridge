from contextlib import contextmanager

from .audit_integration import record_event
from .database import transaction
from .transitions import AuthorizationRequired, DependencyIncomplete


def record_denial(
    db,
    workflow_id,
    owner_id,
    revision,
    *,
    step_id=None,
    attempt_id=None,
):
    with transaction(db):
        owned = db.execute(
            """
            SELECT r.revision
            FROM workflow_revisions AS r
            JOIN workflows AS w ON w.id = r.workflow_id
            WHERE w.id = ?
              AND w.owner_id = ?
              AND r.revision = ?
            """,
            (workflow_id, owner_id, revision),
        ).fetchone()

        if owned is None:
            return

        if attempt_id is not None:
            attempt = db.execute(
                """
                SELECT step_id
                FROM execution_attempts
                WHERE id = ?
                  AND workflow_id = ?
                  AND revision = ?
                  AND actor_id = ?
                """,
                (attempt_id, workflow_id, revision, owner_id),
            ).fetchone()

            step_id = attempt["step_id"] if attempt else None

        if step_id is not None:
            step = db.execute(
                """
                SELECT step_id FROM workflow_steps
                WHERE workflow_id = ?
                  AND revision = ?
                  AND step_id = ?
                """,
                (workflow_id, revision, step_id),
            ).fetchone()

            if step is None:
                step_id = None

        record_event(
            db,
            workflow_id,
            owner_id,
            "AUTHORIZATION_DENIED",
            revision=revision,
            step_id=step_id,
        )


@contextmanager
def authorization_transaction(
    db,
    workflow_id,
    owner_id,
    revision,
    *,
    step_id=None,
    attempt_id=None,
):
    if db.in_transaction:
        raise RuntimeError("Independent transaction required")

    try:
        with transaction(db):
            yield

    except (AuthorizationRequired, DependencyIncomplete) as error:
        try:
            record_denial(
                db,
                workflow_id,
                owner_id,
                revision,
                step_id=step_id,
                attempt_id=attempt_id,
            )
        except Exception:  # noqa: BLE001 - Preserve original authorization rejection
            error.add_note("Authorization denial audit unavailable")

        raise
