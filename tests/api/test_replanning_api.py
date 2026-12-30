"""Recovery proposals must be reviewed before replacing a workflow revision."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from govbridge.main import app
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    token = "synthetic-replanning-test-only-123456789012"
    path = tmp_path / "m7.db"
    monkeypatch.setenv("GOVBRIDGE_LOCAL_TOKEN", token)
    monkeypatch.setenv("GOVBRIDGE_DB_PATH", str(path))
    intent = CitizenIntent.model_validate(
        {
            "goal": "Travel to Ooty",
            "domain": "travel",
            "constraints": {
                "origin": "blr",
                "destination": "ooty",
                "travel": "both",
                "departure_date": "2030-01-01",
            },
        }
    )
    with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as client:
        created = client.post(
            "/api/workflows",
            json={"plan": coordinate(intent).plan.model_dump(mode="json")},
        )
        assert created.status_code == 201
        yield client, "/api/workflows/" + created.json()["workflow_id"], path


REQUEST = {
    "revision": 1,
    "failed_step_id": "ksrtc_search_routes",
    "location": "blr",
    "available_from": "2030-01-01T21:00:00+05:30",
}


def test_reviewed_multimodal_alternative(workflow):
    api, base, _ = workflow
    preview = api.post(base + "/replans/preview", json=REQUEST)
    assert preview.status_code == 200, preview.text
    proposed = preview.json()
    assert proposed["provenance"] == "SYNTHETIC"
    assert proposed["external_completion_verified"] is False
    assert [
        leg["service"]["mode"] for leg in proposed["alternative"]["itinerary"]["legs"]
    ] == ["rail", "bus"]
    assert api.get(base).json()["revision"] == 1
    url = base + "/replans/accept"
    assert api.post(url, json={**REQUEST, "reviewed_hash": "0" * 64}).status_code == 403
    reviewed = {**REQUEST, "reviewed_hash": proposed["proposal_hash"]}
    accepted = api.post(url, json=reviewed)
    assert accepted.status_code == 201, accepted.text
    assert api.get(base).json()["revision"] == 2
    assert api.post(url, json=reviewed).status_code in (403, 409)
    step = next(
        s
        for s in proposed["plan"]["steps"]
        if (s["operation"] or {}).get("provider") == "irctc"
    )
    path = base + "/steps/" + step["id"]
    action = api.get(path + "/approval-preview?revision=2")
    assert action.status_code == 200, action.text
    grant = api.post(
        path + "/approvals",
        json={
            "revision": 2,
            "ttl_seconds": 60,
            "reviewed_hash": action.json()["action_hash"],
        },
    )
    assert grant.status_code == 201, grant.text
    claim = api.post(
        base + "/claims",
        json={
            "revision": 2,
            "step_id": step["id"],
            "approval_id": grant.json()["approval_id"],
        },
    )
    assert claim.status_code == 200, claim.text
    attempt = base + "/attempts/" + claim.json()["attempt_id"]
    executed = api.post(attempt + "/execute", json={"revision": 2})
    assert executed.status_code == 200, executed.text
    assert executed.json()["external_completion_verified"] is False
    assessed = api.post(
        attempt + "/recovery-assessment",
        json={"revision": 2, "signal": "FAILED_COMPENSATION", "compensation": "cancel"},
    )
    assert assessed.status_code == 200, assessed.text
    result = assessed.json()
    assert result["provider_outcome"] == "UNKNOWN"
    assert result["compensation_proposal"]["separate_approval_required"]


def test_owner_is_checked_on_both_replan_routes(workflow):
    api, base, path = workflow
    with sqlite3.connect(path) as db:
        db.execute("UPDATE workflows SET owner_id='other'")
    assert api.post(base + "/replans/preview", json=REQUEST).status_code == 404
    assert (
        api.post(
            base + "/replans/accept", json={**REQUEST, "reviewed_hash": "0" * 64}
        ).status_code
        == 404
    )
