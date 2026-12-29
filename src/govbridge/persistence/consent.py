import sqlite3
import time
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .audit_integration import record_event
from .database import transaction
from .repository import canonical_json, get_workflow
from .transitions import AuthorizationRequired

MAX_CONSENT_SECONDS = 3600

ALLOWED_SCOPES = {
    ("digilocker", "govbridge", "document_review"): {
        "document_type",
        "issuer_reference",
    },
}


class ConsentScope(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
    )

    issuer: str
    recipient: str
    purpose: str
    fields: tuple[str, ...] = Field(
        min_length=1,
        max_length=10,
    )

    @field_validator("fields")
    @classmethod
    def validate_fields(cls, fields):
        if len(fields) != len(set(fields)):
            raise ValueError("Duplicate consent fields")

        return tuple(sorted(fields))


def validate_scope(scope: ConsentScope) -> None:
    allowed = ALLOWED_SCOPES.get((scope.issuer, scope.recipient, scope.purpose))

    if allowed is None or not set(scope.fields) <= allowed:
        raise AuthorizationRequired("Consent scope is unsupported")


def current_epoch() -> int:
    return int(time.time())


def check_context(db, workflow_id, owner_id, revision):
    workflow = get_workflow(db, workflow_id, owner_id)

    if workflow["state"] not in {
        "VALIDATED",
        "AWAITING_APPROVAL",
        "EXECUTING",
        "AWAITING_USER",
    }:
        raise AuthorizationRequired("Workflow is inactive")

    latest = db.execute(
        "SELECT MAX(revision) FROM workflow_revisions WHERE workflow_id = ?",
        (workflow_id,),
    ).fetchone()[0]

    if latest is None or latest != revision:
        raise AuthorizationRequired("Revision is not current")


def grant_consent(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    scope: ConsentScope,
    ttl_seconds: int,
    revision: int = 1,
) -> str:
    validate_scope(scope)

    if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= MAX_CONSENT_SECONDS:
        raise ValueError("Invalid consent duration")

    consent_id = uuid4().hex

    with transaction(db):
        check_context(db, workflow_id, owner_id, revision)

        now = current_epoch()

        db.execute(
            "INSERT INTO consents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                consent_id,
                workflow_id,
                revision,
                owner_id,
                scope.issuer,
                scope.recipient,
                scope.purpose,
                canonical_json(list(scope.fields)),
                now,
                now + ttl_seconds,
                None,
            ),
        )

        record_event(
            db,
            workflow_id,
            owner_id,
            "CONSENT_GRANTED",
            revision=revision,
            consent_id=consent_id,
        )

    return consent_id


def require_consent(
    db: sqlite3.Connection,
    consent_id: str,
    workflow_id: str,
    owner_id: str,
    scope: ConsentScope,
    revision: int = 1,
) -> None:
    validate_scope(scope)
    check_context(db, workflow_id, owner_id, revision)

    now = current_epoch()

    row = db.execute(
        """
        SELECT id FROM consents
        WHERE id = ?
          AND workflow_id = ?
          AND revision = ?
          AND actor_id = ?
          AND issuer = ?
          AND recipient = ?
          AND purpose = ?
          AND fields_json = ?
          AND granted_at <= ?
          AND expires_at > ?
          AND revoked_at IS NULL
        """,
        (
            consent_id,
            workflow_id,
            revision,
            owner_id,
            scope.issuer,
            scope.recipient,
            scope.purpose,
            canonical_json(list(scope.fields)),
            now,
            now,
        ),
    ).fetchone()

    if row is None:
        raise AuthorizationRequired("Valid consent is required")


def revoke_consent(
    db: sqlite3.Connection,
    consent_id: str,
    workflow_id: str,
    owner_id: str,
) -> None:
    with transaction(db):
        get_workflow(db, workflow_id, owner_id)

        row = db.execute(
            """
            SELECT revision FROM consents
            WHERE id = ?
              AND workflow_id = ?
              AND actor_id = ?
              AND revoked_at IS NULL
            """,
            (consent_id, workflow_id, owner_id),
        ).fetchone()

        if row is None:
            raise AuthorizationRequired("Consent cannot be revoked")

        result = db.execute(
            """
            UPDATE consents
            SET revoked_at = MAX(?, granted_at)
            WHERE id = ?
              AND workflow_id = ?
              AND actor_id = ?
              AND revoked_at IS NULL
            """,
            (
                current_epoch(),
                consent_id,
                workflow_id,
                owner_id,
            ),
        )

        if result.rowcount != 1:
            raise AuthorizationRequired("Consent cannot be revoked")

        record_event(
            db,
            workflow_id,
            owner_id,
            "CONSENT_REVOKED",
            revision=row["revision"],
            consent_id=consent_id,
        )
