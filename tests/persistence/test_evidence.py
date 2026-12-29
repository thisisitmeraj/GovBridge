import json

import pytest

from govbridge.persistence.evidence import (
    parse_action_evidence,
    parse_validation_evidence,
)
from govbridge.persistence.repository import WorkflowIntegrityError

VALID_EVIDENCE = {
    "step_id": "ksrtc_search_routes",
    "attempt_id": "attempt1",
    "action_hash": "a" * 64,
    "acknowledged_at": 1000,
    "external_completion_verified": False,
}

VALID_ACTION = {
    "operation": {
        "provider": "ksrtc",
        "operation": "search_routes",
    },
    "capability": {
        "mode": "ASSISTED",
    },
    "data_fields_shared": [],
}


def test_valid_evidence():
    payload = json.dumps([VALID_EVIDENCE])

    assert parse_validation_evidence(payload) == [VALID_EVIDENCE]


@pytest.mark.parametrize(
    "payload",
    [
        "{",
        "null",
        "{}",
        "[]",
        "123",
        '"invalid"',
        "[null]",
        "[123]",
        "[{}]",
        json.dumps([VALID_EVIDENCE] * 51),
    ],
)
def test_invalid_evidence_collection(payload):
    with pytest.raises(WorkflowIntegrityError):
        parse_validation_evidence(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("step_id", ""),
        ("step_id", "a" * 65),
        ("attempt_id", ""),
        ("attempt_id", 123),
        ("action_hash", "invalid"),
        ("action_hash", "g" * 64),
        ("acknowledged_at", -1),
        ("acknowledged_at", "1000"),
        ("acknowledged_at", True),
        ("external_completion_verified", True),
        ("unexpected_field", "unexpected"),
    ],
)
def test_invalid_evidence_field(field, value):
    evidence = {**VALID_EVIDENCE, field: value}

    with pytest.raises(WorkflowIntegrityError):
        parse_validation_evidence(json.dumps([evidence]))


@pytest.mark.parametrize("field", list(VALID_EVIDENCE))
def test_missing_evidence_field(field):
    evidence = VALID_EVIDENCE.copy()
    del evidence[field]

    with pytest.raises(WorkflowIntegrityError):
        parse_validation_evidence(json.dumps([evidence]))


def test_valid_action():
    assert parse_action_evidence(json.dumps(VALID_ACTION)) == VALID_ACTION


@pytest.mark.parametrize(
    "payload",
    [
        "{",
        "null",
        "[]",
        "{}",
        "123",
        '"invalid"',
    ],
)
def test_invalid_action_object(payload):
    with pytest.raises(WorkflowIntegrityError):
        parse_action_evidence(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("operation", None),
        ("operation", "search_routes"),
        ("operation", []),
        ("capability", None),
        ("capability", "ASSISTED"),
        ("capability", []),
        ("data_fields_shared", None),
        ("data_fields_shared", {}),
        ("data_fields_shared", ["aadhaar"]),
    ],
)
def test_invalid_action_field(field, value):
    action = {**VALID_ACTION, field: value}

    with pytest.raises(WorkflowIntegrityError):
        parse_action_evidence(json.dumps(action))


@pytest.mark.parametrize("field", list(VALID_ACTION))
def test_missing_action_field(field):
    action = VALID_ACTION.copy()
    del action[field]

    with pytest.raises(WorkflowIntegrityError):
        parse_action_evidence(json.dumps(action))
