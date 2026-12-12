import pytest

from govbridge.planning.clarification import interpret_request


def test_ready_request():
    result = interpret_request("Travel from Bengaluru to Ooty by bus on 2099-01-01")

    assert result.status == "READY"
    assert result.intent is not None
    assert result.actionable is False


def test_missing_information():
    result = interpret_request("I want to travel")

    assert result.status == "NEEDS_CLARIFICATION"
    assert len(result.questions) == 4


def test_ambiguous_date():
    result = interpret_request(
        "Travel from Bengaluru to Ooty by bus on 2099-01-01 or 2099-01-02"
    )

    assert result.status == "NEEDS_CLARIFICATION"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Travel from UnknownCity to Ooty by bus",
        "Travel on 2000-01-01",
        "Travel on 2099-02-30",
    ],
)
def test_invalid_request(text):
    result = interpret_request(text)

    assert result.status == "INVALID"
    assert result.intent is None
    assert result.actionable is False
