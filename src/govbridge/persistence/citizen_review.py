import sqlite3

from govbridge.capabilities import capabilities

from . import consent
from .audit_integration import record_event
from .database import transaction
from .evidence import parse_action_evidence, parse_validation_evidence
from .integrity import verify_graph
from .repository import (
    WorkflowIntegrityError,
    WorkflowNotFound,
    canonical_json,
    get_workflow,
    sha256,
)
from .transitions import (
    AuthorizationRequired,
    DependencyIncomplete,
)


def describe_review(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str = "review",
    revision: int = 1,
    *,
    verify_completed: bool = False,
) -> dict:
    consent.check_context(db, workflow_id, owner_id, revision)

    workflow = get_workflow(db, workflow_id, owner_id)

    if workflow["state"] != "EXECUTING":
        raise AuthorizationRequired("Workflow is not executing")

    plan = verify_graph(db, workflow_id, owner_id, revision)

    steps = {step.id: step for step in plan.steps}
    review = steps.get(step_id)

    if review is None:
        raise WorkflowNotFound("Review step not found")

    if (
        review.kind != "review"
        or not review.requires_approval
        or not review.dependencies
    ):
        raise AuthorizationRequired("Unsupported review step")

    rows = db.execute(
        """
        SELECT step_id, state
        FROM workflow_steps
        WHERE workflow_id = ?
          AND revision = ?
        """,
        (workflow_id, revision),
    ).fetchall()

    states = {row["step_id"]: row["state"] for row in rows}

    allowed_states = (
        {"COMPLETED"} if verify_completed else {"PENDING", "AWAITING_APPROVAL"}
    )

    if states[step_id] not in allowed_states:
        raise AuthorizationRequired("Review is not pending")

    provider_ids = {step.id for step in plan.steps if step.kind == "provider"}

    validation_ids = {step.id for step in plan.steps if step.kind == "validation"}

    if set(review.dependencies) != validation_ids:
        raise AuthorizationRequired("Incomplete validation coverage")

    covered = set()
    handoffs = []
    validations = []
    now = consent.current_epoch()

    for dependency in sorted(review.dependencies):
        parent = steps[dependency]

        if parent.kind != "validation" or states[dependency] != "COMPLETED":
            raise DependencyIncomplete("Completed validation required")

        record = db.execute(
            """
            SELECT *
            FROM validation_results
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
              AND actor_id = ?
            """,
            (
                workflow_id,
                revision,
                dependency,
                owner_id,
            ),
        ).fetchone()

        if record is None:
            raise DependencyIncomplete("Validation evidence missing")

        if (
            sha256(record["evidence_json"]) != record["evidence_hash"]
            or record["external_completion_verified"] != 0
            or record["outcome"] != "LOCAL_HANDOFFS_VALIDATED"
            or record["validated_at"] > now
        ):
            raise WorkflowIntegrityError("Invalid validation evidence")

        evidence = parse_validation_evidence(record["evidence_json"])

        evidence_ids = [item["step_id"] for item in evidence]

        if len(evidence_ids) != len(set(evidence_ids)) or set(evidence_ids) != set(
            parent.dependencies
        ):
            raise WorkflowIntegrityError("Validation evidence coverage mismatch")

        for item in evidence:
            provider_step = steps[item["step_id"]]

            if (
                provider_step.kind != "provider"
                or provider_step.operation is None
                or item["external_completion_verified"] is not False
                or provider_step.id in covered
            ):
                raise WorkflowIntegrityError("Invalid provider evidence")

            handoff = db.execute(
                """
                SELECT e.action_hash,
                       a.action_json,
                       v.handoff_url,
                       v.recorded_at,
                       h.acknowledged_at
                FROM execution_attempts AS e
                JOIN execution_evidence AS v
                  ON v.attempt_id = e.id
                JOIN handoff_acknowledgements AS h
                  ON h.attempt_id = e.id
                JOIN approvals AS a
                  ON a.id = e.approval_id
                WHERE e.id = ?
                  AND e.workflow_id = ?
                  AND e.revision = ?
                  AND e.step_id = ?
                  AND e.actor_id = ?
                  AND e.state = 'AWAITING_USER'
                  AND e.outcome_code = 'HANDOFF_PREPARED'
                  AND h.actor_id = e.actor_id
                  AND h.action_hash = e.action_hash
                  AND a.action_hash = e.action_hash
                  AND h.acknowledgement = 'HANDOFF_REVIEWED'
                  AND h.external_completion_verified = 0
                  AND v.external_completion_verified = 0
                """,
                (
                    item["attempt_id"],
                    workflow_id,
                    revision,
                    provider_step.id,
                    owner_id,
                ),
            ).fetchone()

            if (
                handoff is None
                or states[provider_step.id] != "AWAITING_USER"
                or handoff["action_hash"] != item["action_hash"]
                or handoff["acknowledged_at"] != item["acknowledged_at"]
                or not (
                    handoff["recorded_at"]
                    <= handoff["acknowledged_at"]
                    <= record["validated_at"]
                    <= now
                )
            ):
                raise WorkflowIntegrityError("Handoff evidence has changed")

            action = parse_action_evidence(handoff["action_json"])

            capability = capabilities(
                provider_step.operation.provider,
                provider_step.operation.operation,
            )

            if (
                sha256(handoff["action_json"]) != handoff["action_hash"]
                or capability.mode != "ASSISTED"
                or action["operation"]
                != provider_step.operation.model_dump(mode="json")
                or action["capability"] != capability.model_dump(mode="json")
                or action["data_fields_shared"] != []
                or handoff["handoff_url"] != capability.url
            ):
                raise AuthorizationRequired("Provider capability or evidence changed")

            covered.add(provider_step.id)

            handoffs.append(
                {
                    "step_id": provider_step.id,
                    "attempt_id": item["attempt_id"],
                    "action_hash": item["action_hash"],
                    "operation": provider_step.operation.model_dump(mode="json"),
                    "mode": "ASSISTED",
                    "handoff_url": handoff["handoff_url"],
                    "acknowledged_at": item["acknowledged_at"],
                    "external_completion_verified": False,
                }
            )

        validations.append(
            {
                "step_id": dependency,
                "evidence_hash": record["evidence_hash"],
                "validated_at": record["validated_at"],
            }
        )

    if covered != provider_ids:
        raise AuthorizationRequired("Incomplete provider coverage")

    revision_row = db.execute(
        """
        SELECT plan_hash
        FROM workflow_revisions
        WHERE workflow_id = ?
          AND revision = ?
        """,
        (workflow_id, revision),
    ).fetchone()

    return {
        "contract_version": 1,
        "workflow_id": workflow_id,
        "revision": revision,
        "actor_id": owner_id,
        "step_id": step_id,
        "plan_hash": revision_row["plan_hash"],
        "parameters": plan.intent.constraints.model_dump(mode="json"),
        "handoffs": sorted(handoffs, key=lambda item: item["step_id"]),
        "validations": validations,
        "outcome": "LOCAL_REVIEW_ONLY",
        "external_completion_verified": False,
        "consequence": (
            "Confirm local orchestration review only. "
            "No external booking, payment, document "
            "retrieval or permit approval is verified."
        ),
    }


def preview_review(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    step_id: str = "review",
    revision: int = 1,
) -> dict:
    with transaction(db):
        review = describe_review(
            db,
            workflow_id,
            owner_id,
            step_id,
            revision,
        )

        return {
            "review": review,
            "review_hash": sha256(canonical_json(review)),
        }


def confirm_review(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    reviewed_hash: str,
    step_id: str = "review",
    revision: int = 1,
) -> dict:
    from .repository import utc_now
    from .states import StepState, validate_step_transition
    from .transitions import StaleState

    with transaction(db):
        review = describe_review(
            db,
            workflow_id,
            owner_id,
            step_id,
            revision,
        )

        payload = canonical_json(review)
        review_hash = sha256(payload)

        if reviewed_hash != review_hash:
            raise AuthorizationRequired("Reviewed summary has changed")

        now = consent.current_epoch()

        row = db.execute(
            """
            SELECT state
            FROM workflow_steps
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
            """,
            (workflow_id, revision, step_id),
        ).fetchone()

        current = StepState(row["state"])

        targets = (
            StepState.READY,
            StepState.RUNNING,
        )

        if current == StepState.PENDING:
            targets = (
                StepState.AWAITING_APPROVAL,
                *targets,
            )

        for target in targets:
            validate_step_transition(current, target)

            updated = db.execute(
                """
                UPDATE workflow_steps
                SET state = ?, updated_at = ?
                WHERE workflow_id = ?
                  AND revision = ?
                  AND step_id = ?
                  AND state = ?
                """,
                (
                    target,
                    utc_now(),
                    workflow_id,
                    revision,
                    step_id,
                    current,
                ),
            )

            if updated.rowcount != 1:
                raise StaleState("Review state has changed")

            current = target

        db.execute(
            """
            INSERT INTO citizen_reviews (
                workflow_id,
                revision,
                step_id,
                actor_id,
                review_json,
                review_hash,
                confirmed_at,
                outcome,
                external_completion_verified
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                'LOCAL_REVIEW_CONFIRMED', 0
            )
            """,
            (
                workflow_id,
                revision,
                step_id,
                owner_id,
                payload,
                review_hash,
                now,
            ),
        )

        validate_step_transition(
            StepState.RUNNING,
            StepState.COMPLETED,
        )

        updated = db.execute(
            """
            UPDATE workflow_steps
            SET state = 'COMPLETED',
                updated_at = ?
            WHERE workflow_id = ?
              AND revision = ?
              AND step_id = ?
              AND state = 'RUNNING'
            """,
            (
                utc_now(),
                workflow_id,
                revision,
                step_id,
            ),
        )

        if updated.rowcount != 1:
            raise StaleState("Review completion failed")

        record_event(
            db,
            workflow_id,
            owner_id,
            "REVIEW_CONFIRMED",
            revision=revision,
            step_id=step_id,
            previous_state="RUNNING",
            next_state="COMPLETED",
        )

        return {
            "workflow_id": workflow_id,
            "revision": revision,
            "step_id": step_id,
            "review_hash": review_hash,
            "confirmed_at": now,
            "outcome": "LOCAL_REVIEW_CONFIRMED",
            "external_completion_verified": False,
        }
