from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from .states import WorkflowState


class ProgressStatus(StrEnum):
    PLANNED = "PLANNED"
    READY_FOR_APPROVAL = "READY_FOR_APPROVAL"
    EXECUTING = "EXECUTING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    AWAITING_USER = "AWAITING_USER"
    VALIDATION_REQUIRED = "VALIDATION_REQUIRED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    FINALIZATION_REQUIRED = "FINALIZATION_REQUIRED"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    REPLANNING = "REPLANNING"


class ProgressFacts(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
    )

    workflow_state: WorkflowState

    uncertain_outcome: bool = False
    active_execution: bool = False
    approval_required: bool = False
    acknowledgement_required: bool = False
    validation_required: bool = False
    review_required: bool = False
    local_review_confirmed: bool = False
    failed_step: bool = False
    blocked_step: bool = False


def derive_progress(
    facts: ProgressFacts,
) -> ProgressStatus:
    state = facts.workflow_state

    if state in {
        WorkflowState.COMPLETED,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    }:
        return ProgressStatus(state.value)

    if facts.uncertain_outcome or state == WorkflowState.RECONCILIATION_REQUIRED:
        return ProgressStatus.RECONCILIATION_REQUIRED

    if facts.active_execution:
        return ProgressStatus.EXECUTING

    if facts.failed_step:
        return ProgressStatus.BLOCKED

    if state == WorkflowState.REPLANNING:
        return ProgressStatus.REPLANNING

    if facts.approval_required:
        return ProgressStatus.AWAITING_APPROVAL

    if facts.acknowledgement_required:
        return ProgressStatus.AWAITING_USER

    if facts.validation_required:
        return ProgressStatus.VALIDATION_REQUIRED

    if facts.review_required:
        return ProgressStatus.REVIEW_REQUIRED

    if facts.blocked_step:
        return ProgressStatus.BLOCKED

    if facts.local_review_confirmed:
        return ProgressStatus.FINALIZATION_REQUIRED

    if state == WorkflowState.PLANNED:
        return ProgressStatus.PLANNED

    if state == WorkflowState.VALIDATED:
        return ProgressStatus.READY_FOR_APPROVAL

    if state == WorkflowState.AWAITING_APPROVAL:
        return ProgressStatus.AWAITING_APPROVAL

    if state == WorkflowState.AWAITING_USER:
        return ProgressStatus.AWAITING_USER

    return ProgressStatus.BLOCKED
