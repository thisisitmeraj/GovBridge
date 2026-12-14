import pytest
from pydantic import ValidationError

from govbridge.persistence import consent
from govbridge.persistence.consent import (
    ConsentScope,
    grant_consent,
    require_consent,
    revoke_consent,
)
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowNotFound,
    create_workflow,
)
from govbridge.persistence.transitions import AuthorizationRequired
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

    intent = CitizenIntent(
        goal="Compare Bengaluru to Ooty travel",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-15",
            travel="both",
        ),
    )

    with connect_database(tmp_path / "test.db") as db:
        migrate(db)

        wid = create_workflow(db, "owner1", coordinate(intent).plan)

        yield db, wid


@pytest.fixture
def scope():
    return ConsentScope(
        issuer="digilocker",
        recipient="govbridge",
        purpose="document_review",
        fields=("document_type",),
    )


def test_grant_and_verify(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, "owner1", scope, 60)

    require_consent(db, cid, wid, "owner1", scope)


def test_expired_consent(workflow, scope, monkeypatch):
    db, wid = workflow

    cid = grant_consent(db, wid, "owner1", scope, 60)

    monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

    with pytest.raises(AuthorizationRequired):
        require_consent(db, cid, wid, "owner1", scope)


def test_revoked_consent(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, "owner1", scope, 60)

    revoke_consent(db, cid, wid, "owner1")

    with pytest.raises(AuthorizationRequired):
        require_consent(db, cid, wid, "owner1", scope)


def test_cross_owner_grant_denied(workflow, scope):
    db, wid = workflow

    with pytest.raises(WorkflowNotFound):
        grant_consent(db, wid, "owner2", scope, 60)


def test_cross_owner_access_denied(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, "owner1", scope, 60)

    with pytest.raises(WorkflowNotFound):
        require_consent(db, cid, wid, "owner2", scope)


def test_cross_owner_revocation_denied(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, "owner1", scope, 60)

    with pytest.raises(WorkflowNotFound):
        revoke_consent(db, cid, wid, "owner2")


@pytest.mark.parametrize(
    "duration",
    [0, -1, 3601, True, 1.5, "60"],
)
def test_invalid_duration(workflow, scope, duration):
    db, wid = workflow

    with pytest.raises(ValueError):
        grant_consent(db, wid, "owner1", scope, duration)


@pytest.mark.parametrize(
    "changes",
    [
        {"recipient": "external_service"},
        {"issuer": "unknown"},
        {"purpose": "advertising"},
        {"fields": ("aadhaar_number",)},
    ],
)
def test_unsupported_scope(workflow, scope, changes):
    db, wid = workflow

    invalid = ConsentScope.model_validate(scope.model_dump() | changes)

    with pytest.raises(AuthorizationRequired):
        grant_consent(db, wid, "owner1", invalid, 60)


def test_expanded_scope_denied(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, "owner1", scope, 60)

    expanded = ConsentScope.model_validate(
        scope.model_dump()
        | {
            "fields": (
                "document_type",
                "issuer_reference",
            )
        }
    )

    with pytest.raises(AuthorizationRequired):
        require_consent(db, cid, wid, "owner1", expanded)


def test_duplicate_fields_rejected(scope):
    with pytest.raises(ValidationError):
        ConsentScope.model_validate(
            scope.model_dump() | {"fields": ("document_type", "document_type")}
        )


def test_missing_consent_denied(workflow, scope):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired):
        require_consent(db, "missing", wid, "owner1", scope)


def test_wrong_revision_denied(workflow, scope):
    db, wid = workflow

    with pytest.raises(AuthorizationRequired):
        grant_consent(db, wid, "owner1", scope, 60, revision=2)


def test_cancelled_workflow_denied(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, "owner1", scope, 60)

    db.execute(
        "UPDATE workflows SET state = 'CANCELLED' WHERE id = ?",
        (wid,),
    )

    with pytest.raises(AuthorizationRequired):
        require_consent(db, cid, wid, "owner1", scope)


def test_repeated_revocation_denied(workflow, scope):
    db, wid = workflow

    cid = grant_consent(db, wid, "owner1", scope, 60)

    revoke_consent(db, cid, wid, "owner1")

    with pytest.raises(AuthorizationRequired):
        revoke_consent(db, cid, wid, "owner1")


def test_consent_not_action_approval(workflow, scope):
    db, wid = workflow

    grant_consent(db, wid, "owner1", scope, 60)

    assert db.execute("SELECT COUNT(*) FROM approvals").fetchone()[0] == 0
