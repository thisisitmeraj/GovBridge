import pytest
from fastapi.testclient import TestClient

from govbridge.main import app

client = TestClient(app)

URL = "/api/planning/intent"


def test_complete_intent():
    response = client.post(
        URL,
        json={"text": "Travel from Bengaluru to Ooty by bus on 2099-01-15"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "READY"
    assert data["mode"] == "DETERMINISTIC"
    assert data["actionable"] is False

    constraints = data["intent"]["constraints"]

    assert constraints["origin"] == "blr"
    assert constraints["destination"] == "ooty"
    assert constraints["travel"] == "bus"
    assert constraints["departure_date"] == "2099-01-15"


def test_incomplete_intent():
    response = client.post(
        URL,
        json={"text": "I want to travel to Ooty"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "NEEDS_CLARIFICATION"
    assert response.json()["questions"]


def test_invalid_location():
    response = client.post(
        URL,
        json={"text": "Travel from Atlantis to Ooty by bus on 2099-01-15"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "INVALID"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"text": ""},
        {"text": "   "},
        {"text": 123},
        {"text": None},
        {"text": "a" * 2001},
        {"text": "Travel to Ooty", "allow_external": True},
        {"text": "Travel to Ooty", "actionable": True},
        {"text": "Travel to Ooty", "api_key": "fake"},
    ],
)
def test_invalid_request(payload):
    response = client.post(URL, json=payload)
    assert response.status_code == 422


def test_existing_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_no_external_inference(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Unexpected external HTTP request")

    monkeypatch.setattr("httpx.post", blocked)

    response = client.post(
        URL,
        json={"text": "Travel from Bengaluru to Ooty by bus on 2099-01-15"},
    )

    assert response.status_code == 200


PLAN_URL = "/api/planning/plan"


@pytest.fixture
def citizen_intent():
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


def test_create_dependency_plan(citizen_intent):
    response = client.post(PLAN_URL, json=citizen_intent)

    assert response.status_code == 200

    data = response.json()

    assert data["mode"] == "DETERMINISTIC"
    assert data["actionable"] is False
    assert data["plan"]["actionable"] is False
    assert len(data["plan"]["steps"]) == 6
    assert len(data["activity"]) == 3
    assert data["graph"]["order"][-1] == "review"


@pytest.mark.parametrize(
    ("travel", "expected"),
    [
        ("bus", {"ksrtc", "tnstc_setc"}),
        ("rail", {"irctc"}),
        ("both", {"ksrtc", "tnstc_setc", "irctc"}),
    ],
)
def test_transport_selection(citizen_intent, travel, expected):
    citizen_intent["constraints"]["travel"] = travel

    response = client.post(PLAN_URL, json=citizen_intent)

    assert response.status_code == 200

    providers = {
        step["operation"]["provider"]
        for step in response.json()["plan"]["steps"]
        if step["operation"] is not None
        and step["operation"]["operation"] == "search_routes"
    }

    assert providers == expected


def test_incomplete_plan(citizen_intent):
    del citizen_intent["constraints"]["departure_date"]

    response = client.post(PLAN_URL, json=citizen_intent)

    assert response.status_code == 422
    assert response.json()["detail"]["questions"]


def test_identical_locations(citizen_intent):
    citizen_intent["constraints"]["destination"] = "Bengaluru"

    response = client.post(PLAN_URL, json=citizen_intent)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "field",
    ["allow_external", "approved", "actionable", "steps"],
)
def test_reject_untrusted_controls(citizen_intent, field):
    citizen_intent[field] = True

    response = client.post(PLAN_URL, json=citizen_intent)

    assert response.status_code == 422


def test_intent_to_plan():
    response = client.post(
        URL,
        json={"text": "Travel from Bengaluru to Ooty by bus on 2099-01-15"},
    )

    assert response.status_code == 200

    intent = response.json()["intent"]

    plan = client.post(PLAN_URL, json=intent)

    assert plan.status_code == 200
    assert plan.json()["actionable"] is False


def test_plan_without_external_http(citizen_intent, monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Unexpected external HTTP request")

    monkeypatch.setattr("httpx.post", blocked)

    response = client.post(PLAN_URL, json=citizen_intent)

    assert response.status_code == 200
