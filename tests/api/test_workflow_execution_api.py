"""HTTP boundary tests for explicit durable workflow operations."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from govbridge.persistence import consent
from govbridge.persistence.approval import grant_approval, preview_action
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import create_workflow
from govbridge.persistence.states import StepState, WorkflowState
from govbridge.persistence.transitions import transition_step, transition_workflow
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints
from govbridge.workflow_auth import LOCAL_ACTOR
from govbridge.workflow_execution_api import router

TOKEN = "synthetic-local-token-for-api-tests-123456789"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
MISSING = "a" * 32


def client(monkeypatch, tmp_path):
    monkeypatch.setenv("GOVBRIDGE_LOCAL_TOKEN", TOKEN)
    monkeypatch.setenv("GOVBRIDGE_DB_PATH", str(tmp_path / "api.sqlite"))
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_execution_routes_require_authentication(monkeypatch, tmp_path):
    api = client(monkeypatch, tmp_path)
    assert api.get(f"/api/workflows/{MISSING}/progress").status_code == 401
    assert (
        api.post(
            f"/api/workflows/{MISSING}/claims",
            json={"step_id": "provider", "approval_id": MISSING},
        ).status_code
        == 401
    )


def test_owner_scoped_reads_and_recovery_hide_missing_resources(monkeypatch, tmp_path):
    api = client(monkeypatch, tmp_path)
    paths = (
        f"/api/workflows/{MISSING}/progress",
        f"/api/workflows/{MISSING}/audit",
        f"/api/workflows/{MISSING}/reviews/review/preview",
    )
    for path in paths:
        response = api.get(path, headers=AUTH)
        assert response.status_code == 404
        assert response.json() == {"detail": "Resource not found"}

    response = api.post(
        f"/api/workflows/{MISSING}/attempts/{MISSING}/recover",
        headers=AUTH,
        json={"revision": 1},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Resource not found"}


def test_mutations_require_explicit_strict_body(monkeypatch, tmp_path):
    api = client(monkeypatch, tmp_path)
    cases = (
        (
            f"/api/workflows/{MISSING}/claims",
            {"step_id": "step", "approval_id": MISSING, "unexpected": 1},
        ),
        (f"/api/workflows/{MISSING}/attempts/{MISSING}/execute", {}),
        (f"/api/workflows/{MISSING}/schedule", {"revision": "1"}),
        (
            f"/api/workflows/{MISSING}/attempts/{MISSING}/acknowledge",
            {"reviewed_hash": "invalid"},
        ),
        (f"/api/workflows/{MISSING}/validations/validate", {"revision": 0}),
        (
            f"/api/workflows/{MISSING}/reviews/review/confirm",
            {"reviewed_hash": "invalid"},
        ),
        (f"/api/workflows/{MISSING}/finalize", {"revision": "1"}),
        (f"/api/workflows/{MISSING}/attempts/{MISSING}/recover", {"revision": "1"}),
    )
    for path, body in cases:
        assert api.post(path, headers=AUTH, json=body).status_code == 422


def test_audit_pagination_is_bounded(monkeypatch, tmp_path):
    api = client(monkeypatch, tmp_path)
    path = f"/api/workflows/{MISSING}/audit"
    assert api.get(f"{path}?limit=101", headers=AUTH).status_code == 422
    assert api.get(f"{path}?after_sequence=-1", headers=AUTH).status_code == 422


def test_internal_error_is_redacted(monkeypatch, tmp_path):
    api = client(monkeypatch, tmp_path)

    def fail(*_args, **_kwargs):
        raise RuntimeError("synthetic private marker")

    monkeypatch.setattr(
        "govbridge.workflow_execution_api.collect_progress",
        fail,
    )
    response = api.get(f"/api/workflows/{MISSING}/progress", headers=AUTH)
    assert response.status_code == 500
    assert response.json() == {"detail": "Workflow request failed"}
    assert "synthetic private marker" not in response.text


def test_assisted_workflow_lifecycle_through_api(monkeypatch, tmp_path):
    api = client(monkeypatch, tmp_path)
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)
    database_path = tmp_path / "api.sqlite"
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
    with connect_database(database_path) as db:
        migrate(db)
        workflow_id = create_workflow(db, LOCAL_ACTOR, coordinate(intent).plan)
        transition_workflow(
            db,
            workflow_id,
            LOCAL_ACTOR,
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
        )
        providers = [
            row["step_id"]
            for row in db.execute(
                "SELECT step_id FROM workflow_steps "
                "WHERE workflow_id = ? AND kind = 'provider'",
                (workflow_id,),
            )
        ]
        approvals = {}
        for step_id in providers:
            transition_step(
                db,
                workflow_id,
                LOCAL_ACTOR,
                step_id,
                StepState.PENDING,
                StepState.AWAITING_APPROVAL,
            )
            preview = preview_action(db, workflow_id, LOCAL_ACTOR, step_id)
            approvals[step_id] = grant_approval(
                db,
                workflow_id,
                LOCAL_ACTOR,
                step_id,
                preview["action_hash"],
                60,
            )

    base = f"/api/workflows/{workflow_id}"
    assert api.get(f"{base}/progress", headers=AUTH).json()["status"] == (
        "AWAITING_APPROVAL"
    )

    attempts = []
    for step_id, approval_id in approvals.items():
        claim = api.post(
            f"{base}/claims",
            headers=AUTH,
            json={"step_id": step_id, "approval_id": approval_id, "revision": 1},
        )
        assert claim.status_code == 200, claim.text
        attempts.append(claim.json())

    first = attempts[0]
    execution = api.post(
        f"{base}/attempts/{first['attempt_id']}/execute",
        headers=AUTH,
        json={"revision": 1},
    )
    assert execution.status_code == 200, execution.text
    assert execution.json()["state"] == "AWAITING_USER"
    assert execution.json()["external_completion_verified"] is False

    batch = api.post(f"{base}/schedule", headers=AUTH, json={"revision": 1})
    assert batch.status_code == 200, batch.text
    assert len(batch.json()["workers"]) == len(providers) - 1
    assert all(worker["status"] == "RECORDED" for worker in batch.json()["workers"])

    recovered = api.post(
        f"{base}/attempts/{first['attempt_id']}/recover",
        headers=AUTH,
        json={"revision": 1},
    )
    assert recovered.status_code == 200
    assert recovered.json() == {"status": "PRESERVED"}

    for attempt in attempts:
        acknowledgement = api.post(
            f"{base}/attempts/{attempt['attempt_id']}/acknowledge",
            headers=AUTH,
            json={"reviewed_hash": attempt["action_hash"], "revision": 1},
        )
        assert acknowledgement.status_code == 200, acknowledgement.text
        assert acknowledgement.json()["external_completion_verified"] is False

    assert api.get(f"{base}/progress", headers=AUTH).json()["status"] == (
        "VALIDATION_REQUIRED"
    )
    validated = api.post(
        f"{base}/validations/validate", headers=AUTH, json={"revision": 1}
    )
    assert validated.status_code == 200, validated.text
    assert validated.json()["evidence_count"] == len(providers)

    preview = api.get(f"{base}/reviews/review/preview", headers=AUTH)
    assert preview.status_code == 200, preview.text
    confirmed = api.post(
        f"{base}/reviews/review/confirm",
        headers=AUTH,
        json={"reviewed_hash": preview.json()["review_hash"], "revision": 1},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["external_completion_verified"] is False

    final = api.post(f"{base}/finalize", headers=AUTH, json={"revision": 1})
    assert final.status_code == 200, final.text
    assert final.json()["outcome"] == "LOCAL_WORKFLOW_COMPLETED"
    assert final.json()["external_completion_verified"] is False
    assert api.get(f"{base}/progress", headers=AUTH).json()["status"] == ("COMPLETED")

    audit = api.get(f"{base}/audit?limit=5", headers=AUTH)
    assert audit.status_code == 200, audit.text
    assert len(audit.json()["events"]) == 5
    cursor = audit.json()["next_after_sequence"]
    next_page = api.get(f"{base}/audit?limit=5&after_sequence={cursor}", headers=AUTH)
    assert next_page.status_code == 200
    assert all(event["sequence"] > cursor for event in next_page.json()["events"])
