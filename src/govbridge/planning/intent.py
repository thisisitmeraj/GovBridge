from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from govbridge.interoperability.locations import resolve_location


class IntentModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TravelConstraints(IntentModel):
    origin: str | None = Field(default=None, max_length=100)
    destination: str | None = Field(default=None, max_length=100)
    departure_date: date | None = None
    travel: Literal["bus", "rail", "both"] | None = None
    passengers: int = Field(default=1, ge=1, le=20, strict=True)
    budget_minor: int | None = Field(default=None, gt=0, strict=True)
    preference: Literal["cheapest", "fastest", "fewest_transfers"] | None = None

    @field_validator("origin", "destination")
    @classmethod
    def normalize_location(cls, value):
        if value is None:
            return None

        return resolve_location(value).id

    @field_validator("departure_date", mode="before")
    @classmethod
    def validate_date_type(cls, value):
        if value is None:
            return None

        if type(value) is date:
            return value

        if isinstance(value, str):
            parsed = date.fromisoformat(value)

            if parsed.isoformat() == value:
                return parsed

        raise ValueError("Use an ISO date: YYYY-MM-DD")

    @field_validator("departure_date")
    @classmethod
    def validate_date(cls, value):
        india = timezone(timedelta(hours=5, minutes=30))

        if value is not None and value < datetime.now(india).date():
            raise ValueError("Departure date cannot be in the past")

        return value


class CitizenIntent(IntentModel):
    goal: str = Field(min_length=1, max_length=2000)
    domain: Literal["travel"]
    constraints: TravelConstraints

    @field_validator("goal")
    @classmethod
    def validate_goal(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Goal cannot be empty")

        return value


class IntentAssessment(IntentModel):
    status: Literal["READY", "NEEDS_CLARIFICATION"]
    missing_fields: tuple[str, ...] = ()
    questions: tuple[str, ...] = ()


def assess_intent(intent: CitizenIntent) -> IntentAssessment:
    constraints = intent.constraints

    required = {
        "origin": "Where are you travelling from?",
        "destination": "Where do you want to travel?",
        "departure_date": "When do you want to travel?",
        "travel": "Do you prefer bus, rail or both?",
    }

    missing = []
    questions = []

    for field, question in required.items():
        if getattr(constraints, field) is None:
            missing.append(field)
            questions.append(question)

    if constraints.origin is not None and (
        constraints.origin == constraints.destination
    ):
        questions.append(
            "Origin and destination are identical. Please confirm your destination."
        )

    return IntentAssessment(
        status="NEEDS_CLARIFICATION" if questions else "READY",
        missing_fields=tuple(missing),
        questions=tuple(questions),
    )
