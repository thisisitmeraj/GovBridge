import pytest
from fastapi.testclient import TestClient

from govbridge.main import app

client = TestClient(app)
URL = "/api/planning/plan"


@pytest.fixture
def payload():
    return {
        "goal": "Plan an interstate journey",
        "domain": "travel",
        "constraints": {
            "origin": "Bengaluru",
            "destination": "Ooty",
            "departure_date": "2099-01-15",
            "travel": "both",
        },
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("passengers", True),
        ("passengers", "2"),
        ("passengers", 2.0),
        ("passengers", 0),
        ("passengers", 21),
        ("budget_minor", True),
        ("budget_minor", "300000"),
        ("budget_minor", 300000.0),
        ("budget_minor", -100),
        ("departure_date", 4072204800),
        ("departure_date", "2099-01-15T00:00:00"),
        ("departure_date", "20990115"),
        ("departure_date", "2020-01-01"),
        ("departure_date", "2099-02-30"),
        ("origin", "x" * 101),
        ("destination", "Atlantis"),
        ("travel", "flight"),
        ("approved", True),
        ("provider_url", "https://example.com"),
        ("allow_external", True),
    ],
)
def test_invalid_constraints(payload, field, value):
    payload["constraints"][field] = value

    response = client.post(URL, json=payload)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "goal",
    ["", "   ", "a" * 2001],
)
def test_invalid_goal(payload, goal):
    payload["goal"] = goal

    assert client.post(URL, json=payload).status_code == 422


def test_valid_strict_constraints(payload):
    payload["constraints"]["passengers"] = 2
    payload["constraints"]["budget_minor"] = 300000

    response = client.post(URL, json=payload)

    assert response.status_code == 200
    assert response.json()["actionable"] is False


def test_unsupported_domain(payload):
    payload["domain"] = "banking"

    assert client.post(URL, json=payload).status_code == 422
