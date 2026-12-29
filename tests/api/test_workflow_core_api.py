"""HTTP contract checks for local workflow, consent, and approval routes."""

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints
from govbridge.workflow_core_api import router

TOKEN = "synthetic-local-token-12345678901234567890"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GOVBRIDGE_DB_PATH", str(tmp_path / "api.db"))
    monkeypatch.setenv("GOVBRIDGE_LOCAL_TOKEN", TOKEN)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as test_client:
        yield test_client, tmp_path / "api.db"


def plan_payload():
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
    return coordinate(intent).plan.model_dump(mode="json")


def create(client):
    response = client.post(
        "/api/workflows", json={"plan": plan_payload()}, headers=AUTH
    )
    assert response.status_code == 201, response.text
    return response.json()["workflow_id"]


def test_create_and_read_owner_scoped(client):
    http, database = client
    workflow_id = create(http)
    response = http.get(f"/api/workflows/{workflow_id}", headers=AUTH)
    assert response.status_code == 200
    assert response.json()["state"] == "VALIDATED"
    assert response.json()["revision"] == 1
    assert response.json()["plan"]["actionable"] is False
    assert response.json()["steps"]

    # A caller cannot choose a different actor through request headers.
    with sqlite3.connect(database) as db:
        db.execute(
            "UPDATE workflows SET owner_id = ? WHERE id = ?", ("other", workflow_id)
        )
    denied = http.get(
        f"/api/workflows/{workflow_id}",
        headers={**AUTH, "X-Actor-ID": "other"},
    )
    assert denied.status_code == 404
    assert "other" not in denied.text


def test_authentication_and_strict_create(client):
    http, database = client
    assert http.post("/api/workflows", json={"plan": plan_payload()}).status_code == 401
    assert not database.exists()
    bad = http.post(
        "/api/workflows",
        json={"plan": plan_payload(), "owner_id": "other"},
        headers=AUTH,
    )
    assert bad.status_code == 422


def test_consent_grant_revoke_and_scope_denial(client):
    http, _ = client
    workflow_id = create(http)
    url = f"/api/workflows/{workflow_id}/consents"
    scope = {
        "issuer": "digilocker",
        "recipient": "govbridge",
        "purpose": "document_review",
        "fields": ["document_type"],
    }
    response = http.post(url, json={"scope": scope, "ttl_seconds": 60}, headers=AUTH)
    assert response.status_code == 201, response.text
    consent_id = response.json()["consent_id"]
    revoked = http.post(f"{url}/{consent_id}/revoke", headers=AUTH)
    assert revoked.status_code == 204
    assert http.post(f"{url}/{consent_id}/revoke", headers=AUTH).status_code == 403

    bad_scope = dict(scope, recipient="attacker")
    denied = http.post(url, json={"scope": bad_scope, "ttl_seconds": 60}, headers=AUTH)
    assert denied.status_code == 422
    assert (
        http.post(
            url, json={"scope": scope, "ttl_seconds": 3601}, headers=AUTH
        ).status_code
        == 422
    )


def test_approval_requires_exact_preview_and_can_revoke(client):
    http, _ = client
    workflow_id = create(http)
    step_id = "ksrtc_search_routes"
    preview_url = f"/api/workflows/{workflow_id}/steps/{step_id}/approval-preview"
    preview = http.get(preview_url, headers=AUTH)
    assert preview.status_code == 200, preview.text
    assert preview.json()["action"]["consequence"]
    hash_value = preview.json()["action_hash"]
    grant_url = f"/api/workflows/{workflow_id}/steps/{step_id}/approvals"
    wrong = http.post(
        grant_url,
        json={"reviewed_hash": "0" * 64, "ttl_seconds": 60},
        headers=AUTH,
    )
    assert wrong.status_code == 403
    assert "hash" not in wrong.text
    approval = http.post(
        grant_url,
        json={"reviewed_hash": hash_value, "ttl_seconds": 60},
        headers=AUTH,
    )
    assert approval.status_code == 201, approval.text
    approval_id = approval.json()["approval_id"]
    revoked = http.post(
        f"/api/workflows/{workflow_id}/approvals/{approval_id}/revoke",
        headers=AUTH,
    )
    assert revoked.status_code == 204


def test_invalid_revision_and_id_rejected(client):
    http, _ = client
    workflow_id = create(http)
    assert http.get("/api/workflows/not-an-id", headers=AUTH).status_code == 422
    assert (
        http.get(
            f"/api/workflows/{workflow_id}/steps/ksrtc_search_routes/approval-preview",
            params={"revision": 0},
            headers=AUTH,
        ).status_code
        == 422
    )
