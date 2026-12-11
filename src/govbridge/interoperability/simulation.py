"""Isolated synthetic journey comparison."""

from .composer import compose_itinerary
from .models import Itinerary
from .normalizers import normalize
from .ranking import Preference, RankedJourney, rank_itineraries


def synthetic_itineraries() -> tuple[Itinerary, ...]:
    direct = normalize(
        "ksrtc",
        {
            "provenance": "SYNTHETIC",
            "serviceNumber": "mock-k01",
            "busType": "Express",
            "boardingPoint": "blr-bus",
            "droppingPoint": "ooty-bus",
            "departureTime": "2030-01-01T20:00:00+05:30",
            "arrivalTime": "2030-01-02T05:00:00+05:30",
            "farePaise": 70000,
            "availableSeats": 10,
        },
    )

    first_bus = normalize(
        "ksrtc",
        {
            "provenance": "SYNTHETIC",
            "serviceNumber": "mock-k02",
            "busType": "Express",
            "boardingPoint": "blr-bus",
            "droppingPoint": "mys-bus",
            "departureTime": "2030-01-01T20:00:00+05:30",
            "arrivalTime": "2030-01-01T23:00:00+05:30",
            "farePaise": 25000,
            "availableSeats": 12,
        },
    )

    second_bus = normalize(
        "tnstc_setc",
        {
            "provenance": "SYNTHETIC",
            "corporation": "SETC",
            "trip_id": "mock-t01",
            "category": "Express",
            "from_terminal": "mys-bus",
            "to_terminal": "ooty-bus",
            "starts_at": "2030-01-02T00:30:00+05:30",
            "ends_at": "2030-01-02T05:00:00+05:30",
            "total_paise": 35000,
            "seats_remaining": 8,
        },
    )

    rail = normalize(
        "irctc",
        {
            "provenance": "SYNTHETIC",
            "train": {
                "number": "mock-r01",
                "class": "SL",
            },
            "route": {
                "source": "blr-rail",
                "target": "cbe-rail",
                "departure": "2030-01-01T22:00:00+05:30",
                "arrival": "2030-01-02T06:00:00+05:30",
            },
            "fare": {"paise": 45000},
            "inventory": {"seats": 20},
        },
    )

    connecting_bus = normalize(
        "tnstc_setc",
        {
            "provenance": "SYNTHETIC",
            "corporation": "TNSTC",
            "trip_id": "mock-t02",
            "category": "Express",
            "from_terminal": "cbe-bus",
            "to_terminal": "ooty-bus",
            "starts_at": "2030-01-02T08:00:00+05:30",
            "ends_at": "2030-01-02T11:00:00+05:30",
            "total_paise": 20000,
            "seats_remaining": 6,
        },
    )

    return (
        compose_itinerary((direct,)),
        compose_itinerary((first_bus, second_bus)),
        compose_itinerary((rail, connecting_bus)),
    )


def compare_simulation(
    preference: Preference,
) -> tuple[RankedJourney, ...]:
    itineraries = synthetic_itineraries()

    for itinerary in itineraries:
        if (
            itinerary.legs[0].origin.location.id != "blr"
            or itinerary.legs[-1].destination.location.id != "ooty"
        ):
            raise ValueError("Incomparable journey endpoints")

        if any(
            leg.fare.passenger_count != 1 or leg.service.provenance != "SYNTHETIC"
            for leg in itinerary.legs
        ):
            raise ValueError("Invalid simulation candidate")

    return rank_itineraries(itineraries, preference)
