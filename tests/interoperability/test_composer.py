import pytest

from govbridge.interoperability.composer import (
    compose_itinerary,
    total_duration_minutes,
    total_fare_minor,
)
from govbridge.interoperability.normalizers import normalize


def bus_leg(
    provider="ksrtc",
    origin="blr-bus",
    destination="mys-bus",
    departure="2030-01-01T20:00:00+05:30",
    arrival="2030-01-01T23:00:00+05:30",
    fare=25000,
):
    if provider == "ksrtc":
        return normalize(
            provider,
            {
                "provenance": "SYNTHETIC",
                "serviceNumber": "mock-k01",
                "busType": "Express",
                "boardingPoint": origin,
                "droppingPoint": destination,
                "departureTime": departure,
                "arrivalTime": arrival,
                "farePaise": fare,
            },
        )

    return normalize(
        provider,
        {
            "provenance": "SYNTHETIC",
            "corporation": "SETC",
            "trip_id": "mock-t01",
            "category": "Express",
            "from_terminal": origin,
            "to_terminal": destination,
            "starts_at": departure,
            "ends_at": arrival,
            "total_paise": fare,
        },
    )


def rail_leg():
    return normalize(
        "irctc",
        {
            "provenance": "SYNTHETIC",
            "train": {
                "number": "mock-r01",
                "class": "SL",
            },
            "route": {
                "source": "mys-rail",
                "target": "cbe-rail",
                "departure": "2030-01-02T01:00:00+05:30",
                "arrival": "2030-01-02T07:00:00+05:30",
            },
            "fare": {"paise": 45000},
        },
    )


def second_bus(fare=35000):
    return bus_leg(
        provider="tnstc_setc",
        origin="mys-bus",
        destination="ooty-bus",
        departure="2030-01-02T00:30:00+05:30",
        arrival="2030-01-02T05:00:00+05:30",
        fare=fare,
    )


def test_bus_to_bus():
    itinerary = compose_itinerary((bus_leg(), second_bus()))

    assert len(itinerary.legs) == 2
    assert len(itinerary.transfers) == 1
    assert itinerary.transfers[0].travel_minutes == 0


def test_bus_to_rail():
    itinerary = compose_itinerary((bus_leg(), rail_leg()))

    assert itinerary.legs[1].service.mode == "rail"
    assert itinerary.transfers[0].travel_minutes is None


def test_rail_to_bus():
    following = bus_leg(
        origin="cbe-bus",
        destination="ooty-bus",
        departure="2030-01-02T09:00:00+05:30",
        arrival="2030-01-02T12:00:00+05:30",
    )

    itinerary = compose_itinerary((rail_leg(), following))

    assert itinerary.legs[0].service.mode == "rail"
    assert itinerary.legs[1].service.mode == "bus"


def test_complete_fare():
    itinerary = compose_itinerary((bus_leg(), second_bus()))
    assert total_fare_minor(itinerary) == 60000


def test_missing_fare():
    itinerary = compose_itinerary((bus_leg(), second_bus(fare=None)))
    assert total_fare_minor(itinerary) is None


def test_overnight_duration():
    itinerary = compose_itinerary((bus_leg(), second_bus()))
    assert total_duration_minutes(itinerary) == 540


def test_disconnected_locations():
    with pytest.raises(ValueError):
        compose_itinerary((bus_leg(), bus_leg()))


def test_overlapping_legs():
    following = bus_leg(
        origin="mys-bus",
        destination="ooty-bus",
        departure="2030-01-01T22:00:00+05:30",
        arrival="2030-01-02T05:00:00+05:30",
    )

    with pytest.raises(ValueError):
        compose_itinerary((bus_leg(), following))


def test_empty_itinerary():
    with pytest.raises(ValueError):
        compose_itinerary(())


def test_negative_buffer():
    with pytest.raises(ValueError):
        compose_itinerary((bus_leg(),), buffer_minutes=-1)


def test_single_leg():
    itinerary = compose_itinerary((bus_leg(),))
    assert itinerary.transfers == ()


def test_custom_buffer():
    itinerary = compose_itinerary(
        (bus_leg(), second_bus()),
        buffer_minutes=45,
    )
    assert itinerary.transfers[0].buffer_minutes == 45
