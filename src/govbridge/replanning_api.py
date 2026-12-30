"""Preview a synthetic recovery journey and explicitly accept its reviewed revision."""

import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import AwareDatetime, Field

from .persistence.consent import check_context
from .persistence.database import transaction
from .persistence.integrity import verify_graph
from .persistence.recovery import get_attempt
from .persistence.repository import WorkflowNotFound, canonical_json, list_steps, sha256
from .persistence.revisions import supersede_revision
from .persistence.transitions import AuthorizationRequired, InvalidTransition
from .recovery_policy import FailureCategory, classify_failure, propose_compensation
from .replanning import RecoveryPosition, propose_replan, recovery_legs
from .workflow_api_common import api_error
from .workflow_core_api import Actor, Database, StrictRequest, WorkflowId
from .workflow_execution_api import AttemptId

router = APIRouter(prefix="/api/workflows", tags=["recovery"])


class ReplanRequest(StrictRequest):
    revision: int = Field(ge=1, le=1000000)
    failed_step_id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    location: str = Field(min_length=1, max_length=100)
    available_from: Annotated[AwareDatetime, Field(strict=False)]
    remaining_budget_minor: int | None = Field(default=None, ge=0)
    provider_unavailable: bool = False
    alternative_index: int = Field(default=0, ge=0, lt=100)


class AcceptRequest(ReplanRequest):
    reviewed_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


def _proposal(db, workflow_id, actor, request):
    with transaction(db):
        check_context(db, workflow_id, actor, request.revision)
        plan = verify_graph(db, workflow_id, actor, request.revision)
        completed = tuple(
            step["step_id"]
            for step in list_steps(db, workflow_id, actor, request.revision)
            if step["state"] == "COMPLETED"
        )
    legs = recovery_legs()
    position = RecoveryPosition(
        location=request.location,
        available_from=request.available_from,
        remaining_budget_minor=request.remaining_budget_minor,
    )
    proposed = propose_replan(
        plan,
        request.failed_step_id,
        completed,
        position,
        legs,
        alternative_index=request.alternative_index,
        excluded_provider=next(
            (
                s.operation.provider
                for s in plan.steps
                if s.id == request.failed_step_id and s.operation
            ),
            None,
        )
        if request.provider_unavailable
        else None,
    )
    result = {
        "workflow_id": workflow_id,
        "revision": request.revision,
        "plan": proposed.plan.model_dump(mode="json"),
        "alternative": proposed.alternative.model_dump(mode="json"),
        "affected_step_ids": proposed.affected_step_ids,
        "preserved_step_ids": proposed.preserved_step_ids,
        "preserved_completed_step_ids": proposed.preserved_completed_step_ids,
        "provenance": "SYNTHETIC",
        "external_completion_verified": False,
    }
    return proposed.plan, {**result, "proposal_hash": sha256(canonical_json(result))}


@router.post("/{workflow_id}/replans/preview")
def preview(
    workflow_id: WorkflowId, request: ReplanRequest, actor: Actor, db: Database
):
    try:
        return _proposal(db, workflow_id, actor, request)[1]
    except (WorkflowNotFound, InvalidTransition, sqlite3.Error, ValueError) as exc:
        raise api_error(exc) from None


@router.post("/{workflow_id}/replans/accept", status_code=201)
def accept(workflow_id: WorkflowId, request: AcceptRequest, actor: Actor, db: Database):
    try:
        plan, result = _proposal(db, workflow_id, actor, request)
        if result["proposal_hash"] != request.reviewed_hash:
            raise AuthorizationRequired("Review changed proposal")
        revision = supersede_revision(
            db,
            workflow_id,
            actor,
            request.revision,
            plan,
            expected_completed=result["preserved_completed_step_ids"],
        )
        return {"revision": revision, "external_completion_verified": False}
    except (WorkflowNotFound, InvalidTransition, sqlite3.Error, ValueError) as exc:
        raise api_error(exc) from None


class RecoveryAssessmentRequest(StrictRequest):
    revision: int = Field(ge=1, le=1000000)
    signal: str = Field(min_length=1, max_length=64, pattern=r"^[A-Z_]+$")
    compensation: Literal["cancel", "refund", "rollback"] | None = None


@router.post("/{workflow_id}/attempts/{attempt_id}/recovery-assessment")
def assessment(
    workflow_id: WorkflowId,
    attempt_id: AttemptId,
    request: RecoveryAssessmentRequest,
    actor: Actor,
    db: Database,
):
    """Read local evidence and scoped compensation options without granting authority."""
    try:
        with transaction(db):
            attempt = get_attempt(db, workflow_id, actor, attempt_id, request.revision)
            plan = verify_graph(db, workflow_id, actor, request.revision)
            step = next(s for s in plan.steps if s.id == attempt["step_id"])
            uncertain = attempt["state"] in {"DISPATCHING", "RECONCILIATION_REQUIRED"}
            return {
                "category": FailureCategory.UNCERTAIN
                if uncertain
                else classify_failure(request.signal),
                "local_attempt_state": attempt["state"],
                "provider_outcome": "UNKNOWN",
                "requires_human_review": True,
                "external_completion_verified": False,
                "compensation_proposal": propose_compensation(
                    step.operation.provider,
                    request.compensation,
                    attempt["operation_key"],
                )
                if request.compensation
                else None,
            }
    except (WorkflowNotFound, InvalidTransition, sqlite3.Error, ValueError) as exc:
        raise api_error(exc) from None
