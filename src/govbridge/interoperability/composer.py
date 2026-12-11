"""Provider-independent itinerary composition."""

import itertools

from .models import Itinerary, JourneyLeg, Transfer


def compose_itinerary(
    legs: tuple[JourneyLeg, ...],
    buffer_minutes: int = 30,
) -> Itinerary:
    if not legs:
        raise ValueError("At least one journey leg is required")

    if buffer_minutes < 0:
        raise ValueError("Transfer buffer cannot be negative")

    transfers = []

    for previous, following in itertools.pairwise(legs):
        if previous.destination.location != following.origin.location:
            raise ValueError("Connecting locations do not match")

        if following.departure < previous.arrival:
            raise ValueError("Journey legs overlap")

        same_terminal = previous.destination == following.origin

        transfers.append(
            Transfer(
                origin=previous.destination,
                destination=following.origin,
                travel_minutes=0 if same_terminal else None,
                buffer_minutes=buffer_minutes,
            )
        )

    return Itinerary(
        legs=legs,
        transfers=tuple(transfers),
    )


def total_duration_minutes(itinerary: Itinerary) -> int:
    duration = itinerary.legs[-1].arrival - itinerary.legs[0].departure
    return int(duration.total_seconds() // 60)


def total_fare_minor(itinerary: Itinerary) -> int | None:
    total = 0
    passenger_count = itinerary.legs[0].fare.passenger_count

    for leg in itinerary.legs:
        fare = leg.fare

        if (
            not fare.complete
            or fare.amount_minor is None
            or fare.passenger_count != passenger_count
        ):
            return None

        total += fare.amount_minor

    return total
