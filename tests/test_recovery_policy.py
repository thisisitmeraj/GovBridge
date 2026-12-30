import sqlite3
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from govbridge import recovery_policy as policy


@pytest.mark.parametrize(
    ("signal", "category"),
    [
        ("LOCAL_READ_BUSY", "TRANSIENT"),
        ("MISSED_TRANSFER", "PERMANENT"),
        ("PROVIDER_UNAVAILABLE", "UNAVAILABLE"),
        ("AUTHORIZATION_EXPIRED", "AUTHORIZATION"),
        ("UNCERTAIN_PAYMENT", "UNCERTAIN"),
        ("PARTIAL_COMPLETION", "USER_ACTION"),
        ("FAILED_COMPENSATION", "USER_ACTION"),
        ("UNRECOGNIZED", "UNCERTAIN"),
    ],
)
def test_failure_classification_fails_closed(signal, category):
    assert policy.classify_failure(signal) == category


def busy():
    error = sqlite3.OperationalError("synthetic contention")
    error.sqlite_errorcode = sqlite3.SQLITE_BUSY
    return error


def test_read_retries_keep_scope_and_back_off():
    with (
        patch.object(
            policy, "collect_progress", side_effect=[busy(), busy(), "read"]
        ) as read,
        patch.object(policy.time, "sleep") as sleep,
    ):
        assert policy.read_recovery_progress("db", "wf", "owner", 3) == "read"
    assert [c.args for c in read.call_args_list] == [("db", "wf", "owner", 3)] * 3
    assert [c.args for c in sleep.call_args_list] == [(0.05,), (0.1,)]


def test_exhausted_read_raises_last_failure():
    with (
        patch.object(policy, "collect_progress", side_effect=busy()) as read,
        patch.object(policy.time, "sleep"),
        pytest.raises(sqlite3.OperationalError),
    ):
        policy.read_recovery_progress("db", "wf", "owner", 1)
    assert read.call_count == 3


@pytest.mark.parametrize(
    "error", [PermissionError(), sqlite3.OperationalError("denied")]
)
def test_other_failures_are_not_retried(error):
    with (
        patch.object(policy, "collect_progress", side_effect=error) as read,
        pytest.raises(type(error)),
    ):
        policy.read_recovery_progress("db", "wf", "owner", 1)
    assert read.call_count == 1


KEY = "a" * 64
REF = "b" * 64


def report(**updates):
    fields = {
        "operation_key": KEY,
        "provider": "irctc",
        "reference_digest": REF,
        "event_id": "event-1",
        "aspect": "PAYMENT",
        "outcome": "SUCCEEDED",
        "source": "SYNTHETIC",
    }
    return policy.ReconciliationReport(**(fields | updates))


def reconcile(*reports):
    return policy.reconcile_reports("irctc", KEY, REF, reports)


def test_duplicate_payment_callback_does_not_establish_ticket_or_refund():
    resolved = reconcile(report(), report())
    assert resolved.payment == "SUCCEEDED"
    assert resolved.issuance == resolved.refund == resolved.cancellation == "UNKNOWN"
    assert resolved.synthetic and not resolved.external_completion_verified


@pytest.mark.parametrize(
    "reports",
    [
        [],
        [{"source": "CITIZEN"}],
        [{"provider": "ksrtc"}],
        [{"operation_key": "c" * 64}],
        [{"reference_digest": "d" * 64}],
        [{}, {"outcome": "FAILED", "event_id": "event-2"}],
        [{}, {"outcome": "FAILED"}],
    ],
)
def test_missing_untrusted_mismatched_or_conflicting_evidence_remains_unknown(reports):
    result = reconcile(*(report(**r) for r in reports))
    assert result.payment == "UNKNOWN"
    assert not result.external_completion_verified


def test_reused_callback_id_across_aspects_is_ambiguous_regardless_of_order():
    rows = [report(), report(aspect="ISSUANCE")]
    for items in (rows, rows[::-1]):
        result = reconcile(*items)
        assert result.issuance == result.payment == "UNKNOWN"


def test_failed_refund_preserves_payment_and_escalates_compensation():
    result = reconcile(
        report(), report(aspect="REFUND", outcome="FAILED", event_id="event-2")
    )
    assert result.payment == "SUCCEEDED"
    assert result.refund == "FAILED"
    assert result.requires_human_review
    assert not result.external_completion_verified


def test_caller_cannot_assert_authoritative_provider_access():
    with pytest.raises(ValidationError):
        report(source="AUTHORITATIVE")


@pytest.mark.parametrize(
    ("provider", "operation", "mode"),
    [
        ("irctc", "cancel", "ASSISTED"),
        ("irctc", "refund", "UNAVAILABLE"),
        ("irctc", "rollback", "UNAVAILABLE"),
        ("digilocker", "cancel", "UNAVAILABLE"),
    ],
)
def test_compensation_requires_separate_authorization(provider, operation, mode):
    result = policy.propose_compensation(provider, operation, KEY)
    assert result.mode == mode
    assert result.original_operation_key == KEY
    assert result.separate_approval_required and not result.external_completion_verified


def test_compensation_does_not_accept_unrelated_assisted_operation():
    with pytest.raises(ValueError):
        policy.propose_compensation("irctc", "book", KEY)


def test_rollback_and_cancellation_have_independent_status():
    result = reconcile(
        report(aspect="CANCELLATION"),
        report(event_id="event-2", aspect="ROLLBACK", outcome="FAILED"),
    )
    assert result.cancellation == "SUCCEEDED"
    assert result.rollback == "FAILED"
    assert result.refund == "UNKNOWN"
    assert result.requires_human_review


def test_provider_lookup_is_registry_gated_and_requires_a_scoped_reference():
    lookup = policy.plan_reconciliation("irctc", KEY, REF)
    assert lookup.provider == "irctc" and lookup.operation_key == KEY
    assert lookup.reference_digest == REF
    assert lookup.mode == "UNAVAILABLE"
    assert lookup.next_action == "HUMAN_REVIEW"
    with pytest.raises(ValidationError):
        policy.plan_reconciliation("irctc", KEY, "")


@pytest.mark.parametrize(
    ("provider", "phase"),
    [("irctc", "AWAITING_SEPARATE_REVIEW"), ("digilocker", "UNAVAILABLE")],
)
def test_compensation_review_starts_without_inherited_consent(provider, phase):
    proposal = policy.propose_compensation(provider, "cancel", KEY)
    assert proposal.phase == phase
    assert not proposal.original_consent_accepted
    assert not proposal.execution_authorized


def test_real_sqlite_contention_rechecks_ownership_after_lock_releases(tmp_path):
    from govbridge.persistence.database import connect_database
    from govbridge.persistence.migration import migrate
    from govbridge.persistence.repository import WorkflowNotFound, create_workflow
    from govbridge.planning.coordinator import coordinate
    from govbridge.planning.intent import CitizenIntent, TravelConstraints

    path = tmp_path / "recovery.db"
    with connect_database(path) as writer, connect_database(path) as reader:
        migrate(writer)
        intent = CitizenIntent(
            goal="Travel from Bengaluru to Ooty",
            domain="travel",
            constraints=TravelConstraints(
                origin="Bengaluru",
                destination="Ooty",
                departure_date="2099-01-15",
                travel="both",
            ),
        )
        workflow_id = create_workflow(writer, "owner", coordinate(intent).plan)
        reader.execute("PRAGMA busy_timeout = 0")
        writer.execute("BEGIN IMMEDIATE")
        with (
            patch.object(
                policy.time, "sleep", side_effect=lambda _: writer.rollback()
            ) as wait,
            pytest.raises(WorkflowNotFound),
        ):
            policy.read_recovery_progress(reader, workflow_id, "different-owner")
        wait.assert_called_once_with(0.05)
        assert policy.read_recovery_progress(reader, workflow_id, "owner").revision == 1
        assert reader.total_changes == 0
