"""Deterministic itinerary comparison and ranking."""

from typing import Literal

from .composer import total_duration_minutes, total_fare_minor
from .models import CanonicalModel, Itinerary
from .transfers import TransferStatus, itinerary_status

Preference = Literal["cheapest", "fastest", "fewest_transfers"]


class RankedJourney(CanonicalModel):
    itinerary: Itinerary
    fare_minor: int | None
    duration_minutes: int
    transfer_count: int
    feasibility: TransferStatus
    availability_confirmed: bool


def rank_itineraries(
    itineraries: tuple[Itinerary, ...],
    preference: Preference = "cheapest",
) -> tuple[RankedJourney, ...]:
    if preference not in (
        "cheapest",
        "fastest",
        "fewest_transfers",
    ):
        raise ValueError("Unsupported ranking preference")

    candidates = []

    for itinerary in itineraries:
        feasibility = itinerary_status(itinerary)

        if feasibility == "INFEASIBLE":
            continue

        if any(leg.availability.status == "SOLD_OUT" for leg in itinerary.legs):
            continue

        candidates.append(
            RankedJourney(
                itinerary=itinerary,
                fare_minor=total_fare_minor(itinerary),
                duration_minutes=total_duration_minutes(itinerary),
                transfer_count=len(itinerary.transfers),
                feasibility=feasibility,
                availability_confirmed=all(
                    leg.availability.status == "AVAILABLE"
                    and leg.availability.seats is not None
                    and leg.availability.seats >= leg.fare.passenger_count
                    for leg in itinerary.legs
                ),
            )
        )

    def ranking_key(item: RankedJourney) -> tuple:
        safety = (
            item.feasibility != "FEASIBLE",
            not item.availability_confirmed,
        )

        fare = (
            item.fare_minor is None,
            item.fare_minor or 0,
        )

        if preference == "fastest":
            return (
                *safety,
                item.duration_minutes,
                *fare,
                item.transfer_count,
            )

        if preference == "fewest_transfers":
            return (
                *safety,
                item.transfer_count,
                item.duration_minutes,
                *fare,
            )

        return (
            *safety,
            *fare,
            item.duration_minutes,
            item.transfer_count,
        )

    return tuple(sorted(candidates, key=ranking_key))
