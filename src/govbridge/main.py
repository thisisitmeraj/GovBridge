from datetime import date as Date
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .adapters.contracts import OperationRequest, Provider
from .adapters.registry import execute_operation
from .capabilities import Capability
from .planning_api import router as planning_router
from .replanning_api import router as replanning_router
from .simulation_api import router as simulation_router
from .workflow_core_api import router as workflow_core_router
from .workflow_execution_api import router as workflow_execution_router

app = FastAPI(title="GovBridge", openapi_url=None)
app.include_router(replanning_router)
app.include_router(simulation_router)
app.include_router(planning_router)
app.include_router(workflow_core_router)
app.include_router(workflow_execution_router)


@app.middleware("http")
async def limit_workflow_body(request: Request, call_next):
    if (
        request.url.path.startswith("/api/workflows")
        and len(await request.body()) > 262_144
    ):
        return JSONResponse(status_code=413, content={"detail": "Request too large"})
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def sanitized_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    if request.url.path.startswith("/api/workflows"):
        return JSONResponse(
            status_code=422, content={"detail": "Invalid workflow request"}
        )
    from fastapi.exception_handlers import request_validation_exception_handler

    return await request_validation_exception_handler(request, exc)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


class Journey(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin: Literal["Bengaluru"]
    destination: Literal["Ooty"]
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    travel: Literal["bus", "rail", "both"]

    @field_validator("date")
    @classmethod
    def upcoming(cls, value: str) -> str:
        india = timezone(timedelta(hours=5, minutes=30))

        if Date.fromisoformat(value) < datetime.now(india).date():
            raise ValueError("Choose today or later in India")

        return value


class JourneyPlan(Journey):
    steps: list[Capability]
    availability: None = None
    fare: None = None
    permit_required: None = None


@app.post("/api/journeys")
def plan_journey(request: Journey) -> JourneyPlan:
    providers: list[Provider] = []

    if request.travel in ("bus", "both"):
        providers.extend(("ksrtc", "tnstc_setc"))

    if request.travel in ("rail", "both"):
        providers.append("irctc")

    operations = [
        OperationRequest(
            provider=provider,
            operation="search_routes",
        )
        for provider in providers
    ]

    operations.append(
        OperationRequest(
            provider="tn_epass",
            operation="check_requirement",
        )
    )

    results = [execute_operation(operation) for operation in operations]

    return JourneyPlan(
        **request.model_dump(),
        steps=[result.capability for result in results],
    )
