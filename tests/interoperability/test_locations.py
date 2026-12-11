import pytest

from govbridge.interoperability.locations import (
    LOCATIONS,
    resolve_location,
    resolve_terminal,
)


@pytest.mark.parametrize(
    "alias, expected",
    [
        ("Bangalore", "blr"),
        ("Bengaluru", "blr"),
        ("  BANGALORE  ", "blr"),
        ("Mysore", "mys"),
        ("Mysuru", "mys"),
        ("Udhagamandalam", "ooty"),
        ("Udagamandalam", "ooty"),
        ("Kovai", "cbe"),
        ("Coimbatore", "cbe"),
    ],
)
def test_location_aliases(alias, expected):
    assert resolve_location(alias).id == expected


def test_canonical_location_id():
    assert resolve_location("blr").name == "Bengaluru"


def test_unknown_location():
    with pytest.raises(ValueError):
        resolve_location("Unknown city")


def test_distinct_terminals():
    bus = resolve_terminal("blr-bus")
    rail = resolve_terminal("blr-rail")

    assert bus.location == rail.location
    assert bus.id != rail.id
    assert bus.mode != rail.mode


def test_interstate_locations():
    assert resolve_location("Bengaluru").state == "Karnataka"
    assert resolve_location("Ooty").state == "Tamil Nadu"


def test_unknown_terminal():
    with pytest.raises(ValueError):
        resolve_terminal("unknown-terminal")


def test_registry_immutable():
    with pytest.raises(TypeError):
        LOCATIONS["new"] = resolve_location("blr")


def test_terminal_label():
    assert resolve_terminal("blr-bus").name.startswith("Synthetic")
