"""Owner-scoped workflow creation, consent, and action approval routes."""

import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from .persistence.approval import grant_approval, preview_action, revoke_approval
from .persistence.consent import ConsentScope, grant_consent, revoke_consent
from .persistence.repository import (
    WorkflowIntegrityError,
    WorkflowNotFound,
    create_workflow,
    get_workflow,
    list_steps,
    load_plan,
)
from .persistence.transitions import AuthorizationRequired
from .planning.graph import DependencyPlan
from .workflow_api_common import api_error, get_db
from .workflow_auth import get_actor

router = APIRouter(prefix="/api/workflows", tags=["workflows"])
EXPECTED_ERRORS = (
    WorkflowNotFound,
    WorkflowIntegrityError,
    AuthorizationRequired,
    sqlite3.IntegrityError,
    ValueError,
)

Database = Annotated[sqlite3.Connection, Depends(get_db)]
Actor = Annotated[str, Depends(get_actor)]
WorkflowId = Annotated[
    str, Path(min_length=32, max_length=32, pattern=r"^[a-f0-9]{32}$")
]
GrantId = Annotated[str, Path(min_length=32, max_length=32, pattern=r"^[a-f0-9]{32}$")]
StepId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")]
Revision = Annotated[int, Query(ge=1, le=1000000, strict=True)]


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CreateWorkflowRequest(StrictRequest):
    plan: DependencyPlan


class ApiConsentScope(StrictRequest):
    issuer: Literal["digilocker"]
    recipient: Literal["govbridge"]
    purpose: Literal["document_review"]
    fields: list[Literal["document_type", "issuer_reference"]] = Field(
        min_length=1, max_length=2
    )


class GrantConsentRequest(StrictRequest):
    scope: ApiConsentScope
    ttl_seconds: int = Field(ge=1, le=3600)
    revision: int = Field(default=1, ge=1, le=1000000)


class GrantApprovalRequest(StrictRequest):
    reviewed_hash: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")
    ttl_seconds: int = Field(ge=1, le=900)
    revision: int = Field(default=1, ge=1, le=1000000)


@router.post("", status_code=201)
def create(request: CreateWorkflowRequest, actor: Actor, db: Database) -> dict:
    try:
        workflow_id = create_workflow(db, actor, request.plan)
    except EXPECTED_ERRORS as exc:
        raise api_error(exc) from None
    return {"workflow_id": workflow_id, "state": "VALIDATED", "revision": 1}


@router.get("/{workflow_id}")
def get(workflow_id: WorkflowId, actor: Actor, db: Database) -> dict:
    try:
        workflow = get_workflow(db, workflow_id, actor)
        revision = db.execute(
            "SELECT MAX(revision) FROM workflow_revisions WHERE workflow_id = ?",
            (workflow_id,),
        ).fetchone()[0]
        plan = load_plan(db, workflow_id, actor, revision)
        steps = list_steps(db, workflow_id, actor, revision)
    except EXPECTED_ERRORS as exc:
        raise api_error(exc) from None
    return {
        "workflow_id": workflow_id,
        "state": workflow["state"],
        "revision": revision,
        "plan": plan.model_dump(mode="json"),
        "steps": [
            {
                "step_id": step["step_id"],
                "kind": step["kind"],
                "state": step["state"],
                "requires_approval": bool(step["requires_approval"]),
            }
            for step in steps
        ],
    }


@router.post("/{workflow_id}/consents", status_code=201)
def consent_grant(
    workflow_id: WorkflowId, request: GrantConsentRequest, actor: Actor, db: Database
) -> dict:
    try:
        scope = ConsentScope(
            issuer=request.scope.issuer,
            recipient=request.scope.recipient,
            purpose=request.scope.purpose,
            fields=tuple(request.scope.fields),
        )
        consent_id = grant_consent(
            db, workflow_id, actor, scope, request.ttl_seconds, request.revision
        )
    except EXPECTED_ERRORS as exc:
        raise api_error(exc) from None
    return {"consent_id": consent_id}


@router.post("/{workflow_id}/consents/{consent_id}/revoke", status_code=204)
def consent_revoke(
    workflow_id: WorkflowId, consent_id: GrantId, actor: Actor, db: Database
) -> Response:
    try:
        revoke_consent(db, consent_id, workflow_id, actor)
    except EXPECTED_ERRORS as exc:
        raise api_error(exc) from None
    return Response(status_code=204)


@router.get("/{workflow_id}/steps/{step_id}/approval-preview")
def approval_preview(
    workflow_id: WorkflowId,
    step_id: StepId,
    actor: Actor,
    db: Database,
    revision: Revision = 1,
) -> dict:
    try:
        return preview_action(db, workflow_id, actor, step_id, revision)
    except EXPECTED_ERRORS as exc:
        raise api_error(exc) from None


@router.post("/{workflow_id}/steps/{step_id}/approvals", status_code=201)
def approval_grant(
    workflow_id: WorkflowId,
    step_id: StepId,
    request: GrantApprovalRequest,
    actor: Actor,
    db: Database,
) -> dict:
    try:
        approval_id = grant_approval(
            db,
            workflow_id,
            actor,
            step_id,
            request.reviewed_hash,
            request.ttl_seconds,
            request.revision,
        )
    except EXPECTED_ERRORS as exc:
        raise api_error(exc) from None
    return {"approval_id": approval_id}


@router.post("/{workflow_id}/approvals/{approval_id}/revoke", status_code=204)
def approval_revoke(
    workflow_id: WorkflowId, approval_id: GrantId, actor: Actor, db: Database
) -> Response:
    try:
        revoke_approval(db, approval_id, workflow_id, actor)
    except EXPECTED_ERRORS as exc:
        raise api_error(exc) from None
    return Response(status_code=204)
