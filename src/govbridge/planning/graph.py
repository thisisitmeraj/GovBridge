from typing import Literal

from pydantic import Field

from govbridge.adapters.contracts import OperationRequest

from .intent import CitizenIntent, IntentModel


class PlanStep(IntentModel):
    id: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_]*$",
    )
    kind: Literal["provider", "validation", "review"]
    operation: OperationRequest | None = None
    dependencies: tuple[str, ...] = ()
    reason: str = Field(min_length=1, max_length=500)
    requires_approval: bool = True


class DependencyPlan(IntentModel):
    intent: CitizenIntent
    steps: tuple[PlanStep, ...] = Field(
        min_length=1,
        max_length=50,
    )
    actionable: Literal[False] = False
