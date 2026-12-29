"""HTTP integration across planning, approval, execution and recovery."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from govbridge.main import app
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints


@pytest.fixture
def api(tmp_path, monkeypatch):
    token = "synthetic-workflow-token-12345678901234567890"
    monkeypatch.setenv("GOVBRIDGE_LOCAL_TOKEN", token)
    path = tmp_path / "workflow.db"
    monkeypatch.setenv("GOVBRIDGE_DB_PATH", str(path))
    with TestClient(app) as client:
        yield client, {"Authorization": f"Bearer {token}"}, path


def test_creation_preview_and_owner_isolation(api):
    client, auth, path = api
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
    plan = coordinate(intent).plan.model_dump(mode="json")
    created = client.post("/api/workflows", json={"plan": plan}, headers=auth)
    assert created.status_code == 201, created.text
    workflow = created.json()["workflow_id"]
    base = f"/api/workflows/{workflow}"
    assert client.get(base, headers=auth).status_code == 200
    preview = client.get(
        f"{base}/steps/ksrtc_search_routes/approval-preview", headers=auth
    )
    assert preview.status_code == 200
    grant = client.post(
        f"{base}/steps/ksrtc_search_routes/approvals",
        json={"reviewed_hash": preview.json()["action_hash"], "ttl_seconds": 60},
        headers=auth,
    )
    assert grant.status_code == 201, grant.text
    assert client.get(f"{base}/audit?limit=2", headers=auth).status_code == 200
    assert (
        client.post(
            f"{base}/claims",
            json={
                "step_id": "ksrtc_search_routes",
                "approval_id": grant.json()["approval_id"],
                "revision": 1,
            },
            headers=auth,
        ).status_code
        == 403
    )
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE workflows SET owner_id = 'different' WHERE id = ?", (workflow,)
        )
    for url in (base, f"{base}/progress", f"{base}/audit"):
        assert client.get(url, headers=auth).status_code == 404
    assert (
        client.post(
            f"{base}/attempts/{'a' * 32}/recover", json={"revision": 1}, headers=auth
        ).status_code
        == 404
    )


def test_validation_error_never_echoes_input(api):
    client, auth, _ = api
    response = client.post(
        "/api/workflows",
        json={"owner_id": "private-marker", "plan": {}},
        headers=auth,
    )
    assert response.status_code == 422
    assert "private-marker" not in response.text
    large = client.post(
        "/api/workflows",
        content="x" * 262_145,
        headers={**auth, "Content-Type": "application/json"},
    )
    assert large.status_code == 413
