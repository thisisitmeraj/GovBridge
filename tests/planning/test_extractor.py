import pytest

from govbridge.planning.extractor import extract_intent
from govbridge.planning.intent import assess_intent


def test_complete_request():
    intent = extract_intent("Travel from Bangalore to Ooty by bus on 2099-01-01")

    assert intent.constraints.origin == "blr"
    assert intent.constraints.destination == "ooty"
    assert intent.constraints.travel == "bus"
    assert assess_intent(intent).status == "READY"


def test_incomplete_request():
    intent = extract_intent("I want to travel")

    assert assess_intent(intent).status == "NEEDS_CLARIFICATION"


@pytest.mark.parametrize(
    ("text", "mode"),
    [
        ("Travel by bus", "bus"),
        ("Travel by train", "rail"),
        ("Compare bus and train", "both"),
    ],
)
def test_transport_modes(text, mode):
    assert extract_intent(text).constraints.travel == mode


def test_multiple_dates():
    intent = extract_intent("Travel on 2099-01-01 or 2099-01-02")

    assert intent.constraints.departure_date is None


@pytest.mark.parametrize("text", ["", "   ", "a" * 2001])
def test_invalid_input(text):
    with pytest.raises(ValueError):
        extract_intent(text)
