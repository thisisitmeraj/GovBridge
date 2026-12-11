"""Canonical location and synthetic terminal registry."""

from types import MappingProxyType

from .models import Location, Terminal

LOCATIONS = MappingProxyType(
    {
        "blr": Location(id="blr", name="Bengaluru", state="Karnataka"),
        "mys": Location(id="mys", name="Mysuru", state="Karnataka"),
        "ooty": Location(id="ooty", name="Ooty", state="Tamil Nadu"),
        "cbe": Location(id="cbe", name="Coimbatore", state="Tamil Nadu"),
    }
)

ALIASES = MappingProxyType(
    {
        "bengaluru": "blr",
        "bangalore": "blr",
        "mysuru": "mys",
        "mysore": "mys",
        "ooty": "ooty",
        "udhagamandalam": "ooty",
        "udagamandalam": "ooty",
        "coimbatore": "cbe",
        "kovai": "cbe",
    }
)

TERMINALS = MappingProxyType(
    {
        f"{location.id}-{mode}": Terminal(
            id=f"{location.id}-{mode}",
            name=f"Synthetic {location.name} {mode} terminal",
            location=location,
            mode=mode,
        )
        for location in LOCATIONS.values()
        for mode in ("bus", "rail")
    }
)


def resolve_location(value: str) -> Location:
    key = " ".join(value.casefold().split())
    location_id = ALIASES.get(key, key)

    if location_id not in LOCATIONS:
        raise ValueError("Unknown location")

    return LOCATIONS[location_id]


def resolve_terminal(terminal_id: str) -> Terminal:
    if terminal_id not in TERMINALS:
        raise ValueError("Unknown terminal")

    return TERMINALS[terminal_id]
