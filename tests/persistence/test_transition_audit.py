import sqlite3

import pytest
import test_concurrent_claims as fixtures

from govbridge.persistence.audit import list_audit_events
from govbridge.persistence.database import connect_database
from govbridge.persistence.repository import (
    get_workflow,
    list_steps,
)
from govbridge.persistence.states import StepState, WorkflowState
from govbridge.persistence.transitions import (
    AuthorizationRequired,
    StaleState,
    transition_step,
    transition_workflow,
)

OWNER = "owner1"
STEP = "ksrtc_search_routes"

base_workflow = fixtures.workflow


def step_state(db, wid):
    return next(
        row["state"] for row in list_steps(db, wid, OWNER) if row["step_id"] == STEP
    )


def test_workflow_transition_audit(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        events = list_audit_events(db, wid, OWNER)

        assert len(events) == 2

        event = events[-1]

        assert event["event_type"] == "WORKFLOW_TRANSITION"
        assert event["previous_state"] == "VALIDATED"
        assert event["next_state"] == "AWAITING_APPROVAL"
        assert event["actor_kind"] == "SYSTEM"
        assert event["actor_id"] == "govbridge"
        assert event["revision"] == 1


def test_step_transition_audit(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        transition_step(
            db,
            wid,
            OWNER,
            STEP,
            StepState.PENDING,
            StepState.AWAITING_APPROVAL,
        )

        events = list_audit_events(db, wid, OWNER)
        event = events[-1]

        assert len(events) == 3
        assert event["event_type"] == "STEP_TRANSITION"
        assert event["step_id"] == STEP
        assert event["previous_state"] == "PENDING"
        assert event["next_state"] == "AWAITING_APPROVAL"
        assert step_state(db, wid) == "AWAITING_APPROVAL"


def test_denied_transition_not_recorded_as_success(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(AuthorizationRequired):
            transition_workflow(
                db,
                wid,
                OWNER,
                WorkflowState.AWAITING_APPROVAL,
                WorkflowState.EXECUTING,
            )

        assert list_audit_events(db, wid, OWNER) == before


def test_stale_transition_not_recorded(base_workflow):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        with pytest.raises(StaleState):
            transition_workflow(
                db,
                wid,
                OWNER,
                WorkflowState.VALIDATED,
                WorkflowState.AWAITING_APPROVAL,
            )

        assert list_audit_events(db, wid, OWNER) == before


@pytest.mark.parametrize("kind", ["workflow", "step"])
def test_audit_failure_rolls_back_transition(base_workflow, kind):
    path, wid = base_workflow

    with connect_database(path) as db:
        before = list_audit_events(db, wid, OWNER)

        db.execute(
            """
            CREATE TEMP TRIGGER reject_transition_audit
            BEFORE INSERT ON audit_events
            BEGIN
                SELECT RAISE(ABORT, 'Synthetic audit failure');
            END
            """
        )

        with pytest.raises(sqlite3.IntegrityError):
            if kind == "workflow":
                transition_workflow(
                    db,
                    wid,
                    OWNER,
                    WorkflowState.AWAITING_APPROVAL,
                    WorkflowState.CANCELLED,
                )
            else:
                transition_step(
                    db,
                    wid,
                    OWNER,
                    STEP,
                    StepState.PENDING,
                    StepState.AWAITING_APPROVAL,
                )

        assert get_workflow(db, wid, OWNER)["state"] == ("AWAITING_APPROVAL")
        assert step_state(db, wid) == "PENDING"
        assert list_audit_events(db, wid, OWNER) == before
        assert not db.in_transaction
