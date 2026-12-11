import asyncio

import httpx
import pytest

from govbridge.main import app


def request(method, path, data=None):
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://local",
        ) as client:
            return await client.request(method, path, json=data)

    return asyncio.run(send())


def simulate(**changes):
    return request(
        "POST",
        "/api/simulations/journeys",
        changes,
    )


def test_provider_discovery():
    response = request("GET", "/api/providers")

    assert response.status_code == 200
    assert set(response.json()["providers"]) == {
        "ksrtc",
        "tnstc_setc",
        "irctc",
        "digilocker",
        "tn_epass",
    }


def test_simulation_success():
    response = simulate()

    assert response.status_code == 200
    assert len(response.json()["itineraries"]) == 3


def test_simulation_labelled():
    data = simulate().json()

    assert data["mode"] == "MOCK"
    assert data["provenance"] == "SYNTHETIC"
    assert data["actionable"] is False
    assert "not real" in data["warning"]


def test_cheapest_preference():
    data = simulate(preference="cheapest").json()

    assert data["itineraries"][0]["fare_minor"] == 60000


def test_fewest_transfers_preference():
    data = simulate(preference="fewest_transfers").json()

    assert data["itineraries"][0]["transfer_count"] == 0


def test_fastest_preference():
    assert simulate(preference="fastest").status_code == 200


@pytest.mark.parametrize(
    "changes",
    [
        {"origin": "Chennai"},
        {"destination": "Mumbai"},
        {"preference": "invalid"},
        {"mode": "LIVE"},
        {"action": "book"},
        {"actionable": True},
        {"url": "https://example.org"},
        {"passenger_count": 2},
        {"date": "2030-01-01"},
        {"payload": {}},
    ],
)
def test_invalid_simulation_request(changes):
    assert simulate(**changes).status_code == 422


def test_assisted_endpoint_remains_isolated():
    response = request(
        "POST",
        "/api/journeys",
        {
            "origin": "Bengaluru",
            "destination": "Ooty",
            "date": "2099-01-01",
            "travel": "both",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["fare"] is None
    assert data["availability"] is None
    assert data["permit_required"] is None
    assert "itineraries" not in data
    assert all(step["mode"] == "ASSISTED" for step in data["steps"])
