import pytest

from govbridge.persistence.states import (
    STEP_TRANSITIONS,
    WORKFLOW_TRANSITIONS,
    InvalidTransition,
    validate_step_transition,
    validate_workflow_transition,
)
from govbridge.persistence.states import (
    StepState as S,
)
from govbridge.persistence.states import (
    WorkflowState as W,
)


@pytest.mark.parametrize(
    "current,target",
    [
        (W.PLANNED, W.VALIDATED),
        (W.VALIDATED, W.AWAITING_APPROVAL),
        (W.AWAITING_APPROVAL, W.EXECUTING),
        (W.EXECUTING, W.AWAITING_USER),
        (W.EXECUTING, W.COMPLETED),
        (W.EXECUTING, W.RECONCILIATION_REQUIRED),
        (W.RECONCILIATION_REQUIRED, W.REPLANNING),
        (W.REPLANNING, W.VALIDATED),
    ],
)
def test_valid_workflow_transitions(current, target):
    validate_workflow_transition(current, target)


@pytest.mark.parametrize(
    "current,target",
    [
        (W.PLANNED, W.EXECUTING),
        (W.VALIDATED, W.COMPLETED),
        (W.VALIDATED, W.EXECUTING),
        (W.AWAITING_APPROVAL, W.COMPLETED),
        (W.COMPLETED, W.EXECUTING),
        (W.FAILED, W.EXECUTING),
        (W.CANCELLED, W.EXECUTING),
        (W.RECONCILIATION_REQUIRED, W.EXECUTING),
    ],
)
def test_invalid_workflow_transitions(current, target):
    with pytest.raises(InvalidTransition):
        validate_workflow_transition(current, target)


@pytest.mark.parametrize(
    "current,target",
    [
        (S.PENDING, S.AWAITING_APPROVAL),
        (S.AWAITING_APPROVAL, S.READY),
        (S.READY, S.RUNNING),
        (S.RUNNING, S.AWAITING_USER),
        (S.RUNNING, S.COMPLETED),
        (S.RUNNING, S.RECONCILIATION_REQUIRED),
        (S.RECONCILIATION_REQUIRED, S.COMPLETED),
        (S.READY, S.AWAITING_APPROVAL),
    ],
)
def test_valid_step_transitions(current, target):
    validate_step_transition(current, target)


@pytest.mark.parametrize(
    "current,target",
    [
        (S.PENDING, S.RUNNING),
        (S.PENDING, S.COMPLETED),
        (S.AWAITING_APPROVAL, S.RUNNING),
        (S.READY, S.COMPLETED),
        (S.RUNNING, S.READY),
        (S.COMPLETED, S.RUNNING),
        (S.FAILED, S.RUNNING),
        (S.CANCELLED, S.RUNNING),
        (S.RECONCILIATION_REQUIRED, S.RUNNING),
        (S.RECONCILIATION_REQUIRED, S.READY),
    ],
)
def test_invalid_step_transitions(current, target):
    with pytest.raises(InvalidTransition):
        validate_step_transition(current, target)


def test_all_workflow_states_defined():
    assert set(WORKFLOW_TRANSITIONS) == set(W)


def test_all_step_states_defined():
    assert set(STEP_TRANSITIONS) == set(S)


@pytest.mark.parametrize("state", list(W))
def test_workflow_self_transition_denied(state):
    with pytest.raises(InvalidTransition):
        validate_workflow_transition(state, state)


@pytest.mark.parametrize("state", list(S))
def test_step_self_transition_denied(state):
    with pytest.raises(InvalidTransition):
        validate_step_transition(state, state)
