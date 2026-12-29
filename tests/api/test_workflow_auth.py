"""Authentication boundary for the durable workflow API."""

import secrets

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from govbridge.workflow_auth import get_actor


def _client() -> TestClient:
    app = FastAPI()

    @app.get("/workflow")
    def workflow(actor: str = Depends(get_actor)) -> dict[str, str]:
        return {"actor": actor}

    return TestClient(app)


def test_valid_token_returns_server_actor(monkeypatch) -> None:
    token = secrets.token_urlsafe(32)
    monkeypatch.setenv("GOVBRIDGE_LOCAL_TOKEN", token)
    response = _client().get(
        "/workflow",
        headers={"Authorization": f"Bearer {token}", "X-Owner-Id": "attacker"},
    )
    assert response.status_code == 200
    assert response.json() == {"actor": "local-owner"}


def test_unconfigured_token_fails_closed(monkeypatch) -> None:
    monkeypatch.delenv("GOVBRIDGE_LOCAL_TOKEN", raising=False)
    response = _client().get(
        "/workflow", headers={"Authorization": "Bearer " + "a" * 43}
    )
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_short_configured_token_fails_closed(monkeypatch) -> None:
    monkeypatch.setenv("GOVBRIDGE_LOCAL_TOKEN", "guessable")
    response = _client().get("/workflow", headers={"Authorization": "Bearer guessable"})
    assert response.status_code == 401


def test_missing_wrong_and_malformed_headers_are_rejected(monkeypatch) -> None:
    token = secrets.token_urlsafe(32)
    monkeypatch.setenv("GOVBRIDGE_LOCAL_TOKEN", token)
    client = _client()
    for headers in (
        {},
        {"Authorization": f"Bearer {secrets.token_urlsafe(32)}"},
        {"Authorization": f"Basic {token}"},
        {"Authorization": f"bearer {token}"},
        {"Authorization": f"Bearer  {token}"},
        {"Authorization": f"Bearer {token} extra"},
    ):
        response = client.get("/workflow", headers=headers)
        assert response.status_code == 401
        assert response.json() == {"detail": "Authentication required"}


def test_duplicate_authorization_headers_are_rejected(monkeypatch) -> None:
    token = secrets.token_urlsafe(32)
    monkeypatch.setenv("GOVBRIDGE_LOCAL_TOKEN", token)
    response = _client().get(
        "/workflow",
        headers=[("Authorization", f"Bearer {token}")] * 2,
    )
    assert response.status_code == 401
