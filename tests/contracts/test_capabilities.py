import pytest
from pydantic import ValidationError

from govbridge.capabilities import REGISTRY, Capability, capabilities


def test_registry_is_unique_and_only_exposes_assisted_handoffs():
    assert {item.provider for item in REGISTRY} == {
        "ksrtc",
        "tnstc_setc",
        "irctc",
        "digilocker",
        "tn_epass",
    }
    assert len({(item.provider, item.operation) for item in REGISTRY}) == len(REGISTRY)
    for item in REGISTRY:
        assert capabilities(item.provider, item.operation) == item
        assert item.mode in {"ASSISTED", "UNAVAILABLE"}
        assert bool(item.url) == (item.mode == "ASSISTED")
        if item.operation.startswith("api_"):
            assert item.mode == "UNAVAILABLE"


@pytest.mark.parametrize(
    "provider,operation",
    [
        ("ksrtc", "search_routes"),
        ("tnstc_setc", "search_routes"),
        ("irctc", "search_routes"),
        ("digilocker", "review_documents"),
        ("tn_epass", "check_requirement"),
    ],
)
def test_handoff(provider, operation):
    item = capabilities(provider, operation)
    assert item.mode == "ASSISTED"
    assert item.url.startswith("https://")


def test_unknown_pairs_fail_closed():
    for provider, operation in [("other", "book"), ("digilocker", "search_routes")]:
        item = capabilities(provider, operation)
        assert item.mode == "UNAVAILABLE" and item.url is None


def test_policy_and_refund_coverage_is_operation_specific():
    for provider in ("ksrtc", "tnstc_setc", "irctc"):
        for operation in ("get_schedules", "get_cancellation_policy"):
            assert capabilities(provider, operation).mode == "ASSISTED"
            assert capabilities(provider, "api_" + operation).mode == "UNAVAILABLE"
    assert capabilities("tnstc_setc", "track_refund").mode == "ASSISTED"
    assert capabilities("ksrtc", "track_refund").mode == "UNAVAILABLE"


@pytest.mark.parametrize(
    "url",
    [
        None,
        "http://ksrtc.in/",
        "https://ksrtc.in.example.org/",
        "https://ksrtc.in/?redirect=other",
        "https://www.irctc.co.in/",
    ],
)
def test_rejects_unapproved_handoff(url):
    with pytest.raises(ValidationError):
        Capability(
            provider="ksrtc", operation="search_routes", mode="ASSISTED", url=url
        )
