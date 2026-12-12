from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .planning.clarification import (
    ClarificationResult,
    interpret_request,
)
from .planning.coordinator import PlanningResult, coordinate
from .planning.intent import CitizenIntent, assess_intent
from .planning.validator import PlanValidationError

router = APIRouter(prefix="/api/planning")


class IntentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Request cannot be empty")

        return value


class IntentResponse(ClarificationResult):
    mode: Literal["DETERMINISTIC"] = "DETERMINISTIC"


class PlanResponse(PlanningResult):
    mode: Literal["DETERMINISTIC"] = "DETERMINISTIC"
    actionable: Literal[False] = False


@router.post("/intent")
def extract_citizen_intent(
    request: IntentRequest,
) -> IntentResponse:
    result = interpret_request(request.text)

    return IntentResponse(**result.model_dump())


@router.post("/plan")
def create_plan(request: CitizenIntent) -> PlanResponse:
    assessment = assess_intent(request)

    if assessment.status != "READY":
        raise HTTPException(
            status_code=422,
            detail={
                "status": assessment.status,
                "questions": assessment.questions,
            },
        )

    try:
        result = coordinate(request)
    except PlanValidationError:
        raise HTTPException(
            status_code=422,
            detail="Unable to construct a valid plan",
        ) from None

    return PlanResponse(**result.model_dump())
