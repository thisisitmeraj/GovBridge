from typing import Literal

from pydantic import ValidationError

from .extractor import extract_intent
from .intent import CitizenIntent, IntentModel, assess_intent


class ClarificationResult(IntentModel):
    status: Literal["READY", "NEEDS_CLARIFICATION", "INVALID"]
    intent: CitizenIntent | None = None
    questions: tuple[str, ...] = ()
    actionable: Literal[False] = False


def interpret_request(text: str) -> ClarificationResult:
    try:
        intent = extract_intent(text)
    except (ValidationError, ValueError):
        return ClarificationResult(
            status="INVALID",
            questions=(
                "Please provide a supported journey with valid locations and dates.",
            ),
        )

    assessment = assess_intent(intent)

    return ClarificationResult(
        status=assessment.status,
        intent=intent,
        questions=assessment.questions,
    )
