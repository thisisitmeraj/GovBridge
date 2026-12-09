import asyncio

import httpx
import pytest

from govbridge.main import app


def request(**changes):
    data = {
        "origin": "Bengaluru",
        "destination": "Ooty",
        "date": "2099-01-01",
        "travel": "both",
        **changes,
    }

    async def post():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://local"
        ) as client:
            return await client.post("/api/journeys", json=data)

    return asyncio.run(post())


@pytest.mark.parametrize(
    "changes",
    [
        {"date": "2000-01-01"},
        {"date": "2099-02-30"},
        {"date": 4102444800},
        {"origin": "Unknown"},
        {"destination": "Chennai"},
        {"travel": "flight"},
        {"url": "https://example.org"},
        {"action": "book"},
    ],
)
def test_invalid_request(changes):
    assert request(**changes).status_code == 422


@pytest.mark.parametrize(
    ("travel", "providers"),
    [
        ("bus", {"ksrtc", "tnstc_setc"}),
        ("rail", {"irctc"}),
        ("both", {"ksrtc", "tnstc_setc", "irctc"}),
    ],
)
def test_assisted_journey(travel, providers):
    response = request(travel=travel)
    assert response.status_code == 200
    plan = response.json()
    assert plan["date"] == "2099-01-01"
    assert {s["provider"] for s in plan["steps"]} == providers | {"tn_epass"}
    for step in plan["steps"]:
        assert step["mode"] == "ASSISTED"
        assert step["url"].startswith("https://")
        assert step["operation"] in {"search_routes", "check_requirement"}
    assert plan["availability"] is None and plan["fare"] is None
    assert plan["permit_required"] is None


def test_journey_uses_adapter_registry(monkeypatch):
    from govbridge import main

    original = main.execute_operation
    calls = []

    def tracked_execute(operation):
        calls.append((operation.provider, operation.operation))
        return original(operation)

    monkeypatch.setattr(main, "execute_operation", tracked_execute)

    response = request()

    assert response.status_code == 200
    assert calls == [
        ("ksrtc", "search_routes"),
        ("tnstc_setc", "search_routes"),
        ("irctc", "search_routes"),
        ("tn_epass", "check_requirement"),
    ]
