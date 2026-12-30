"""Proposal-only recovery of a transport search using local synthetic observations."""

import hashlib
import json
from datetime import timedelta, timezone
from typing import Literal

from pydantic import AwareDatetime, Field, field_validator

from govbridge.adapters.contracts import OperationRequest
from govbridge.interoperability.composer import compose_itinerary
from govbridge.interoperability.locations import resolve_location
from govbridge.interoperability.models import JourneyLeg, TransportProvider
from govbridge.interoperability.normalizers import normalize
from govbridge.interoperability.ranking import RankedJourney, rank_itineraries
from govbridge.interoperability.simulation import synthetic_itineraries
from govbridge.planning.graph import DependencyPlan, PlanStep
from govbridge.planning.intent import IntentModel, TravelConstraints
from govbridge.planning.travel_policy import TRANSPORT_MODES, validate_travel_plan


class RecoveryPosition(IntentModel):
    location: str
    available_from: AwareDatetime
    remaining_budget_minor: int | None = Field(default=None, ge=0, strict=True)

    @field_validator("location")
    @classmethod
    def canonical_location(cls, value):
        return resolve_location(value).id


class ReplanProposal(IntentModel):
    plan: DependencyPlan
    alternative: RankedJourney
    affected_step_ids: tuple[str, ...]
    preserved_step_ids: tuple[str, ...]
    preserved_completed_step_ids: tuple[str, ...]
    provenance: Literal["SYNTHETIC"] = "SYNTHETIC"
    fresh_approval_required: Literal[True] = True


def recovery_legs() -> tuple[JourneyLeg, ...]:
    original = tuple(leg for journey in synthetic_itineraries() for leg in journey.legs)
    later_bus = normalize(
        "tnstc_setc",
        {
            "provenance": "SYNTHETIC",
            "corporation": "SETC",
            "trip_id": "mock-recovery-mys-ooty",
            "category": "Express",
            "from_terminal": "mys-bus",
            "to_terminal": "ooty-bus",
            "starts_at": "2030-01-02T03:00:00+05:30",
            "ends_at": "2030-01-02T07:30:00+05:30",
            "total_paise": 50000,
            "seats_remaining": 4,
        },
    )
    return (*original, later_bus)


def rank_alternatives(
    constraints: TravelConstraints,
    position: RecoveryPosition,
    legs: tuple[JourneyLeg, ...],
    *,
    excluded_provider: TransportProvider | None = None,
) -> tuple[RankedJourney, ...]:
    """Rank direct and one-transfer options starting within 24 hours of recovery."""
    if not all(
        (
            constraints.origin,
            constraints.destination,
            constraints.travel,
            constraints.departure_date,
        )
    ):
        raise ValueError("Complete travel constraints required")
    if len(legs) > 64:
        raise ValueError("Recovery search supports at most 64 synthetic legs")
    india = timezone(timedelta(hours=5, minutes=30))
    if position.available_from.astimezone(india).date() < constraints.departure_date:
        raise ValueError("Recovery precedes the planned journey")
    if position.location == constraints.destination:
        return ()
    if (
        constraints.budget_minor is not None
        and position.location != constraints.origin
        and position.remaining_budget_minor is None
    ):
        raise ValueError("Remaining budget required for partial journey")
    budgets = [
        cap
        for cap in (constraints.budget_minor, position.remaining_budget_minor)
        if cap is not None
    ]
    eligible = sorted(
        {
            leg
            for leg in legs
            if timedelta(0)
            <= leg.departure - position.available_from
            < timedelta(days=1)
            and leg.service.provider != excluded_provider
            and constraints.travel in (leg.service.mode, "both")
            and leg.fare.passenger_count == constraints.passengers
            and (
                leg.availability.seats is None
                or leg.availability.seats >= constraints.passengers
            )
        },
        key=lambda leg: leg.model_dump_json(),
    )
    itineraries = []
    for first in eligible:
        if first.origin.location.id != position.location:
            continue
        if first.destination.location.id == constraints.destination:
            itineraries.append(compose_itinerary((first,)))
        else:
            itineraries.extend(
                compose_itinerary((first, second))
                for second in eligible
                if second.origin.location == first.destination.location
                and second.destination.location.id == constraints.destination
                and second.departure >= first.arrival
                and second.departure - first.arrival < timedelta(days=1)
            )

    ranked = rank_itineraries(tuple(itineraries), constraints.preference or "cheapest")
    return tuple(
        item
        for item in ranked
        if not budgets
        or (item.fare_minor is not None and item.fare_minor <= min(budgets))
    )


def propose_replan(
    plan: DependencyPlan,
    failed_step_id: str,
    completed_step_ids: tuple[str, ...],
    position: RecoveryPosition,
    legs: tuple[JourneyLeg, ...],
    *,
    alternative_index: int = 0,
    excluded_provider: TransportProvider | None = None,
) -> ReplanProposal:
    graph = validate_travel_plan(plan)
    steps = {step.id: step for step in plan.steps}
    failed = steps.get(failed_step_id)
    if (
        failed is None
        or failed.operation is None
        or failed.operation.provider not in TRANSPORT_MODES
    ):
        raise ValueError("A transport step is required")

    completed = set(completed_step_ids)
    if not completed <= steps.keys() or any(
        not set(steps[key].dependencies) <= completed for key in completed
    ):
        raise ValueError("Inconsistent completion evidence")
    affected = {failed_step_id}
    for key in graph.order:
        if affected.intersection(steps[key].dependencies):
            affected.add(key)
    if affected & completed:
        raise ValueError("Affected work already has completion evidence")

    ranked = rank_alternatives(
        plan.intent.constraints, position, legs, excluded_provider=excluded_provider
    )
    if type(alternative_index) is not int or not 0 <= alternative_index < len(ranked):
        raise ValueError("Requested alternative unavailable")
    selected = ranked[alternative_index]
    snapshot = json.dumps(
        {
            "alternative": selected.model_dump(mode="json"),
            "constraints": plan.intent.constraints.model_dump(mode="json"),
            "position": position.model_dump(mode="json"),
            "excluded_provider": excluded_provider,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(snapshot.encode()).hexdigest()
    added = []
    used = set(steps)
    sequence = 0

    def new_id():
        nonlocal sequence
        while True:
            sequence += 1
            key = f"replan_{sequence}"
            if key not in used:
                used.add(key)
                return key

    # The travel validator requires discovery of every mode the citizen requested.
    # Retain a separate discovery check if replacing the sole search for that mode.
    other_modes = {
        TRANSPORT_MODES[step.operation.provider]
        for step in plan.steps
        if step.id != failed_step_id
        and step.operation
        and step.operation.operation == "search_routes"
        and step.operation.provider in TRANSPORT_MODES
    }
    mode = TRANSPORT_MODES[failed.operation.provider]
    if (
        failed.operation.operation == "search_routes"
        and mode not in other_modes
        and all(leg.service.mode != mode for leg in selected.itinerary.legs)
    ):
        discovery = failed.model_copy(update={"id": new_id()})
        added.append(discovery)

    for index, leg in enumerate(selected.itinerary.legs, 1):
        key = failed_step_id if index == len(selected.itinerary.legs) else new_id()
        added.append(
            PlanStep(
                id=key,
                kind="provider",
                operation=OperationRequest(
                    provider=leg.service.provider,
                    operator=leg.service.operator,
                    operation="search_routes",
                ),
                dependencies=failed.dependencies,
                reason=(
                    f"Review synthetic service {leg.service.service_id} from {leg.origin.id} "
                    f"to {leg.destination.id} departing {leg.departure.isoformat()}. "
                    f"Recovery proposal SHA-256 {digest}"
                ),
            )
        )
    # Search handoffs are independent. Journey order is in the itinerary. A validation
    # depending on the replaced step must review all of its replacement handoffs.
    revised_steps = []
    for step in plan.steps:
        if step.id == failed_step_id:
            revised_steps.extend(added)
        elif failed_step_id in step.dependencies:
            joined = (
                *step.dependencies,
                *(s.id for s in added if s.id != failed_step_id),
            )
            revised_steps.append(step.model_copy(update={"dependencies": joined}))
        else:
            revised_steps.append(step)
    revised = DependencyPlan(intent=plan.intent, steps=tuple(revised_steps))
    if excluded_provider is not None and any(
        step.id not in completed
        and step.operation
        and step.operation.provider == excluded_provider
        for step in revised.steps
    ):
        raise ValueError("Required discovery provider is unavailable")
    validate_travel_plan(revised)
    return ReplanProposal(
        plan=revised,
        alternative=selected,
        affected_step_ids=tuple(key for key in graph.order if key in affected),
        preserved_step_ids=tuple(key for key in graph.order if key not in affected),
        preserved_completed_step_ids=tuple(
            key for key in graph.order if key in completed
        ),
    )
