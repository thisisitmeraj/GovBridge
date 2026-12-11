import pytest
from test_composer import bus_leg, rail_leg, second_bus

from govbridge.interoperability.composer import compose_itinerary
from govbridge.interoperability.models import Itinerary, Transfer
from govbridge.interoperability.transfers import (
    assess_transfers,
    itinerary_status,
)


def test_same_terminal_transfer():
    itinerary = compose_itinerary((bus_leg(), second_bus()))

    result = assess_transfers(itinerary)[0]

    assert result.status == "FEASIBLE"
    assert result.available_minutes == 90
    assert result.required_minutes == 30


def test_unknown_terminal_travel():
    itinerary = compose_itinerary((bus_leg(), rail_leg()))

    assert itinerary_status(itinerary) == "UNVERIFIED"


def test_insufficient_buffer():
    itinerary = compose_itinerary(
        (bus_leg(), second_bus()),
        buffer_minutes=100,
    )

    assert itinerary_status(itinerary) == "INFEASIBLE"


@pytest.mark.parametrize(
    "travel_minutes, expected",
    [
        (30, "FEASIBLE"),
        (90, "FEASIBLE"),
        (91, "INFEASIBLE"),
        (150, "INFEASIBLE"),
    ],
)
def test_known_terminal_travel(travel_minutes, expected):
    first = bus_leg()
    second = rail_leg()

    itinerary = Itinerary(
        legs=(first, second),
        transfers=(
            Transfer(
                origin=first.destination,
                destination=second.origin,
                travel_minutes=travel_minutes,
                buffer_minutes=30,
            ),
        ),
    )

    assert itinerary_status(itinerary) == expected


def test_single_leg_requires_no_transfer():
    itinerary = compose_itinerary((bus_leg(),))

    assert assess_transfers(itinerary) == ()
    assert itinerary_status(itinerary) == "FEASIBLE"


def test_unknown_travel_with_insufficient_buffer():
    itinerary = compose_itinerary(
        (bus_leg(), rail_leg()),
        buffer_minutes=150,
    )

    assert itinerary_status(itinerary) == "INFEASIBLE"
