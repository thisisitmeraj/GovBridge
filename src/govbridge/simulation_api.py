"""Isolated simulation and provider discovery endpoints."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from .adapters.contracts import Provider
from .adapters.registry import list_providers
from .interoperability.ranking import Preference, RankedJourney
from .interoperability.simulation import compare_simulation

router = APIRouter(prefix="/api")


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    origin: Literal["Bengaluru"] = "Bengaluru"
    destination: Literal["Ooty"] = "Ooty"
    preference: Preference = "cheapest"


class SimulationResponse(BaseModel):
    mode: Literal["MOCK"] = "MOCK"
    provenance: Literal["SYNTHETIC"] = "SYNTHETIC"
    actionable: Literal[False] = False
    warning: str
    request: SimulationRequest
    itineraries: tuple[RankedJourney, ...]


@router.get("/providers")
def discover_providers() -> dict[str, tuple[Provider, ...]]:
    return {"providers": list_providers()}


@router.post("/simulations/journeys")
def simulate_journey(
    request: SimulationRequest,
) -> SimulationResponse:
    return SimulationResponse(
        warning=(
            "Synthetic demonstration only. "
            "Schedules, fares and availability are not real. "
            "Transfer costs are excluded. "
            "Tickets are independent and connections are not guaranteed."
        ),
        request=request,
        itineraries=compare_simulation(request.preference),
    )
