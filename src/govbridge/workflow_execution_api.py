"""Explicit, owner-scoped local workflow execution endpoints."""

import sqlite3
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from .persistence.acknowledgement import acknowledge_handoff
from .persistence.audit import list_audit_events
from .persistence.citizen_review import confirm_review, preview_review
from .persistence.claims import claim_operation
from .persistence.executor import execute_claimed_operation
from .persistence.finalization import finalize_workflow
from .persistence.internal_validation import execute_validation
from .persistence.recovery import recover_interrupted_dispatch
from .persistence.scheduler import execute_batch
from .recovery_policy import read_recovery_progress as collect_progress
from .workflow_api_common import api_error, get_db
from .workflow_auth import get_actor

router = APIRouter(prefix="/api/workflows", tags=["workflows"])
Database = Annotated[sqlite3.Connection, Depends(get_db)]
Actor = Annotated[str, Depends(get_actor)]
WorkflowId = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]
AttemptId = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]
StepId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")]
Revision = Annotated[int, Query(ge=1, le=1000000)]
AuditCursor = Annotated[int, Query(ge=0, le=9223372036854775807)]
AuditLimit = Annotated[int, Query(ge=1, le=100)]


class RevisionRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    revision: int = Field(ge=1, le=1000000)


class ClaimRequest(RevisionRequest):
    step_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")
    approval_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class AcknowledgeRequest(RevisionRequest):
    reviewed_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class ConfirmReviewRequest(RevisionRequest):
    reviewed_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


@router.post("/{workflow_id}/claims")
def claim(
    workflow_id: WorkflowId,
    request: ClaimRequest,
    actor: Actor,
    db: Database,
):
    try:
        return claim_operation(
            db,
            workflow_id,
            actor,
            request.step_id,
            request.approval_id,
            request.revision,
        )
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.post("/{workflow_id}/attempts/{attempt_id}/execute")
def execute(
    workflow_id: WorkflowId,
    attempt_id: AttemptId,
    request: RevisionRequest,
    actor: Actor,
    db: Database,
):
    try:
        return execute_claimed_operation(
            db,
            workflow_id,
            actor,
            attempt_id,
            request.revision,
        )
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.post("/{workflow_id}/schedule")
def schedule(
    workflow_id: WorkflowId,
    request: RevisionRequest,
    actor: Actor,
    db: Database,
):
    try:
        database_path = db.execute("PRAGMA database_list").fetchone()[2]
        if not database_path:
            raise ValueError("Persistent database required")
        return execute_batch(
            FilePath(database_path), workflow_id, actor, request.revision
        )
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.post("/{workflow_id}/attempts/{attempt_id}/acknowledge")
def acknowledge(
    workflow_id: WorkflowId,
    attempt_id: AttemptId,
    request: AcknowledgeRequest,
    actor: Actor,
    db: Database,
):
    try:
        return acknowledge_handoff(
            db,
            workflow_id,
            actor,
            attempt_id,
            request.reviewed_hash,
            request.revision,
        )
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.post("/{workflow_id}/validations/{step_id}")
def validate(
    workflow_id: WorkflowId,
    step_id: StepId,
    request: RevisionRequest,
    actor: Actor,
    db: Database,
):
    try:
        return execute_validation(db, workflow_id, actor, step_id, request.revision)
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.get("/{workflow_id}/reviews/{step_id}/preview")
def review_preview(
    workflow_id: WorkflowId,
    step_id: StepId,
    actor: Actor,
    db: Database,
    revision: Revision = 1,
):
    try:
        return preview_review(db, workflow_id, actor, step_id, revision)
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.post("/{workflow_id}/reviews/{step_id}/confirm")
def review_confirm(
    workflow_id: WorkflowId,
    step_id: StepId,
    request: ConfirmReviewRequest,
    actor: Actor,
    db: Database,
):
    try:
        return confirm_review(
            db,
            workflow_id,
            actor,
            request.reviewed_hash,
            step_id,
            request.revision,
        )
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.post("/{workflow_id}/finalize")
def finalize(
    workflow_id: WorkflowId,
    request: RevisionRequest,
    actor: Actor,
    db: Database,
):
    try:
        return finalize_workflow(db, workflow_id, actor, request.revision)
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.get("/{workflow_id}/progress")
def progress(
    workflow_id: WorkflowId,
    actor: Actor,
    db: Database,
    revision: Revision = 1,
):
    try:
        return collect_progress(db, workflow_id, actor, revision)
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.get("/{workflow_id}/audit")
def audit(
    workflow_id: WorkflowId,
    actor: Actor,
    db: Database,
    after_sequence: AuditCursor = 0,
    limit: AuditLimit = 50,
):
    try:
        events = list_audit_events(
            db,
            workflow_id,
            actor,
            after_sequence=after_sequence,
            limit=limit,
        )
        return {
            "events": events,
            "next_after_sequence": (
                events[-1]["sequence"] if events else after_sequence
            ),
        }
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None


@router.post("/{workflow_id}/attempts/{attempt_id}/recover")
def recover(
    workflow_id: WorkflowId,
    attempt_id: AttemptId,
    request: RevisionRequest,
    actor: Actor,
    db: Database,
):
    try:
        status = recover_interrupted_dispatch(
            db,
            workflow_id,
            actor,
            attempt_id,
            request.revision,
        )
        return {"status": status}
    except Exception as exc:  # noqa: BLE001 - redact all API failures
        raise api_error(exc) from None
