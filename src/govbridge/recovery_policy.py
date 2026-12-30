"""Local recovery decisions. Provider authority is unavailable in the assisted registry."""

import sqlite3
import time
from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, computed_field

from .capabilities import capabilities
from .persistence.progress import WorkflowProgress, collect_progress


class FailureCategory(StrEnum):
    TRANSIENT = "TRANSIENT"
    PERMANENT = "PERMANENT"
    UNAVAILABLE = "UNAVAILABLE"
    AUTHORIZATION = "AUTHORIZATION"
    UNCERTAIN = "UNCERTAIN"
    USER_ACTION = "USER_ACTION"


class FailureSignal(StrEnum):
    LOCAL_READ_BUSY = "LOCAL_READ_BUSY"
    MISSED_TRANSFER = "MISSED_TRANSFER"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    AUTHORIZATION_EXPIRED = "AUTHORIZATION_EXPIRED"
    AUTHORIZATION_REVOKED = "AUTHORIZATION_REVOKED"
    UNCERTAIN_PAYMENT = "UNCERTAIN_PAYMENT"
    PARTIAL_COMPLETION = "PARTIAL_COMPLETION"
    FAILED_COMPENSATION = "FAILED_COMPENSATION"


def classify_failure(signal: FailureSignal | str) -> FailureCategory:
    return {
        FailureSignal.LOCAL_READ_BUSY: FailureCategory.TRANSIENT,
        FailureSignal.MISSED_TRANSFER: FailureCategory.PERMANENT,
        FailureSignal.PROVIDER_UNAVAILABLE: FailureCategory.UNAVAILABLE,
        FailureSignal.AUTHORIZATION_EXPIRED: FailureCategory.AUTHORIZATION,
        FailureSignal.AUTHORIZATION_REVOKED: FailureCategory.AUTHORIZATION,
        FailureSignal.UNCERTAIN_PAYMENT: FailureCategory.UNCERTAIN,
        FailureSignal.PARTIAL_COMPLETION: FailureCategory.USER_ACTION,
        FailureSignal.FAILED_COMPENSATION: FailureCategory.USER_ACTION,
    }.get(signal, FailureCategory.UNCERTAIN)


def read_recovery_progress(
    db: sqlite3.Connection, workflow_id: str, owner_id: str, revision: int = 1
) -> WorkflowProgress:
    """Retry only the scoped local progress read, including its read transaction."""
    for delay in (0.05, 0.1):
        try:
            return collect_progress(db, workflow_id, owner_id, revision)
        except sqlite3.OperationalError as error:
            code = getattr(error, "sqlite_errorcode", 0)
            if code & 0xFF not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            time.sleep(delay)
    return collect_progress(db, workflow_id, owner_id, revision)


Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Aspect = Literal["PAYMENT", "ISSUANCE", "REFUND", "CANCELLATION", "ROLLBACK"]
Outcome = Literal["UNKNOWN", "SUCCEEDED", "FAILED"]


class ReconciliationLookup(BaseModel, frozen=True, extra="forbid"):
    provider: str
    operation_key: Digest
    reference_digest: Digest
    mode: Literal["UNAVAILABLE"]
    next_action: Literal["HUMAN_REVIEW"] = "HUMAN_REVIEW"


def plan_reconciliation(
    provider: str, operation_key: str, reference_digest: str
) -> ReconciliationLookup:
    """Describe the scoped authoritative lookup needed to resolve an unknown effect."""
    permission = capabilities(provider, "api_reconcile")
    return ReconciliationLookup(
        provider=provider,
        operation_key=operation_key,
        reference_digest=reference_digest,
        mode=permission.mode,
    )


class ReconciliationReport(BaseModel, frozen=True, extra="forbid"):
    """A scoped observation. A redacted reference identifies the same transaction."""

    operation_key: Digest
    provider: Annotated[str, Field(pattern=r"^[a-z_]{1,40}$")]
    reference_digest: Digest
    event_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
    aspect: Aspect
    outcome: Outcome
    source: Literal["CITIZEN", "SYNTHETIC"]


class ReconciliationResult(BaseModel, frozen=True, extra="forbid"):
    payment: Outcome
    issuance: Outcome
    refund: Outcome
    cancellation: Outcome
    rollback: Outcome
    synthetic: bool
    requires_human_review: Literal[True] = True
    external_completion_verified: Literal[False] = False


def reconcile_reports(
    provider: str,
    operation_key: str,
    reference_digest: str,
    reports: Iterable[ReconciliationReport],
) -> ReconciliationResult:
    """Summarize local fixture observations, separately from provider verification.

    Only matching synthetic events can demonstrate an outcome. Duplicate deliveries
    collapse by identity. Conflicting evidence cannot replace an earlier result.
    Citizen reports never establish external status.
    """
    events: dict[str, set[tuple[Aspect, Outcome]]] = {}
    for report in reports:
        if (
            report.source == "SYNTHETIC"
            and report.provider == provider
            and report.operation_key == operation_key
            and report.reference_digest == reference_digest
        ):
            events.setdefault(report.event_id, set()).add(
                (report.aspect, report.outcome)
            )

    observations: dict[Aspect, set[Outcome]] = {}
    for entries in events.values():
        for aspect, outcome in entries:
            observations.setdefault(aspect, set()).add(
                outcome if len(entries) == 1 else "UNKNOWN"
            )

    def outcome_for(aspect: Aspect) -> Outcome:
        outcomes = observations.get(aspect, set())
        return next(iter(outcomes)) if len(outcomes) == 1 else "UNKNOWN"

    return ReconciliationResult(
        payment=outcome_for("PAYMENT"),
        issuance=outcome_for("ISSUANCE"),
        refund=outcome_for("REFUND"),
        cancellation=outcome_for("CANCELLATION"),
        rollback=outcome_for("ROLLBACK"),
        synthetic=bool(events),
    )


class CompensationProposal(BaseModel, frozen=True, extra="forbid"):
    """Review data only. A separate workflow must obtain new consent and approval.

    Bind that approval to the exact compensation action, owner and fresh operation
    key. Recheck capability, consent and approval immediately before any handoff.
    No compensation executor is authorized by this policy.
    """

    provider: str
    operation: Literal["cancel", "refund", "rollback"]
    original_operation_key: Digest
    mode: Literal["ASSISTED", "UNAVAILABLE"]
    separate_approval_required: Literal[True] = True
    original_consent_accepted: Literal[False] = False
    execution_authorized: Literal[False] = False
    external_completion_verified: Literal[False] = False

    @computed_field
    @property
    def phase(self) -> Literal["AWAITING_SEPARATE_REVIEW", "UNAVAILABLE"]:
        return "AWAITING_SEPARATE_REVIEW" if self.mode == "ASSISTED" else "UNAVAILABLE"


def propose_compensation(
    provider: str, operation: str, original_operation_key: str
) -> CompensationProposal:
    """Describe a new approval-bound action, without reusing the original approval."""
    permission = capabilities(provider, operation)
    return CompensationProposal(
        provider=provider,
        operation=operation,
        original_operation_key=original_operation_key,
        mode="ASSISTED" if permission.mode == "ASSISTED" else "UNAVAILABLE",
    )
