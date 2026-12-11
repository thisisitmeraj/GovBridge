"""Deterministic transfer feasibility validation."""

from typing import Literal

from pydantic import Field

from .models import CanonicalModel, Itinerary

TransferStatus = Literal["FEASIBLE", "INFEASIBLE", "UNVERIFIED"]


class TransferAssessment(CanonicalModel):
    index: int = Field(ge=0)
    status: TransferStatus
    available_minutes: int
    required_minutes: int | None
    reason: str


def assess_transfers(
    itinerary: Itinerary,
) -> tuple[TransferAssessment, ...]:
    results = []

    for index, transfer in enumerate(itinerary.transfers):
        previous = itinerary.legs[index]
        following = itinerary.legs[index + 1]

        gap = following.departure - previous.arrival
        available = int(gap.total_seconds() // 60)

        required = (
            None
            if transfer.travel_minutes is None
            else transfer.travel_minutes + transfer.buffer_minutes
        )

        if available < transfer.buffer_minutes:
            status = "INFEASIBLE"
            reason = "Insufficient minimum transfer buffer"

        elif required is None:
            status = "UNVERIFIED"
            reason = "Terminal travel time is unknown"

        elif available < required:
            status = "INFEASIBLE"
            reason = "Insufficient terminal travel time"

        else:
            status = "FEASIBLE"
            reason = "Transfer time requirements satisfied"

        results.append(
            TransferAssessment(
                index=index,
                status=status,
                available_minutes=available,
                required_minutes=required,
                reason=reason,
            )
        )

    return tuple(results)


def itinerary_status(itinerary: Itinerary) -> TransferStatus:
    assessments = assess_transfers(itinerary)

    if any(item.status == "INFEASIBLE" for item in assessments):
        return "INFEASIBLE"

    if any(item.status == "UNVERIFIED" for item in assessments):
        return "UNVERIFIED"

    return "FEASIBLE"
