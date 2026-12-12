from govbridge.planning.graph import DependencyPlan
from govbridge.planning.validator import (
    PlanValidationError,
    validate_plan,
)

TRANSPORT_MODES = {
    "ksrtc": "bus",
    "tnstc_setc": "bus",
    "irctc": "rail",
}

TRANSPORT_OPERATIONS = {
    "search_routes",
    "get_schedules",
    "quote_fare",
    "check_availability",
    "get_cancellation_policy",
}

SUPPORT_OPERATIONS = {
    ("digilocker", "review_documents"),
    ("tn_epass", "check_requirement"),
}


def validate_travel_plan(plan: DependencyPlan):
    result = validate_plan(plan)
    travel = plan.intent.constraints.travel
    reviews = []
    discovered_modes = set()

    for step in plan.steps:
        if step.kind == "review":
            reviews.append(step)

            if not step.requires_approval:
                raise PlanValidationError("Citizen approval required")

        if step.operation is None:
            continue

        provider = step.operation.provider
        operation = step.operation.operation

        if provider in TRANSPORT_MODES:
            mode = TRANSPORT_MODES[provider]

            if travel not in (mode, "both"):
                raise PlanValidationError("Transport mode conflicts with intent")

            if operation not in TRANSPORT_OPERATIONS:
                raise PlanValidationError("Operation outside planning scope")

            if operation == "search_routes":
                discovered_modes.add(mode)

        elif (provider, operation) not in SUPPORT_OPERATIONS:
            raise PlanValidationError("Unsupported travel support operation")

    required_modes = {"bus", "rail"} if travel == "both" else {travel}

    if discovered_modes != required_modes:
        raise PlanValidationError("Incomplete transport discovery")

    if len(reviews) != 1:
        raise PlanValidationError("Exactly one review required")

    review = reviews[0]
    steps = {step.id: step for step in plan.steps}

    ancestors = set()
    pending = list(review.dependencies)

    while pending:
        current = pending.pop()

        if current not in ancestors:
            ancestors.add(current)
            pending.extend(steps[current].dependencies)

    if ancestors != set(steps) - {review.id}:
        raise PlanValidationError("Review must depend on every planning step")

    return result
