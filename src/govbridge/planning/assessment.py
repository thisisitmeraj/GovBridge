from typing import Literal

from pydantic import Field

from .graph import PlanStep
from .intent import IntentModel


class AgentAssessment(IntentModel):
    worker: Literal["transport", "documents", "permit"]

    assessment: Literal[
        "CHECK_REQUIRED",
        "NOT_ESTABLISHED",
        "UNKNOWN",
    ]

    reason: str = Field(min_length=1, max_length=300)

    selected: tuple[str, ...] = ()

    provenance: Literal["AI_GENERATED"] = "AI_GENERATED"

    verified: Literal[False] = False


class AgentResult(IntentModel):
    steps: tuple[PlanStep, ...]
    assessment: AgentAssessment
