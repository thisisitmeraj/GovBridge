from govbridge.adapters.contracts import OperationRequest, Provider

from .graph import PlanStep
from .intent import CitizenIntent


def provider_step(
    provider: Provider,
    operation: str,
    reason: str,
) -> PlanStep:
    return PlanStep(
        id=f"{provider}_{operation}",
        kind="provider",
        operation=OperationRequest(
            provider=provider,
            operation=operation,
        ),
        reason=reason,
        requires_approval=True,
    )


def transport_agent(intent: CitizenIntent) -> tuple[PlanStep, ...]:
    providers: list[Provider] = []
    travel = intent.constraints.travel

    if travel in ("bus", "both"):
        providers.extend(("ksrtc", "tnstc_setc"))

    if travel in ("rail", "both"):
        providers.append("irctc")

    return tuple(
        provider_step(
            provider,
            "search_routes",
            "Discover supported transport options",
        )
        for provider in providers
    )


def document_agent(intent: CitizenIntent) -> tuple[PlanStep, ...]:
    # Document necessity has not yet been established.
    # Do not request personal documents automatically.
    return ()


def permit_agent(intent: CitizenIntent) -> tuple[PlanStep, ...]:
    if intent.constraints.destination == "ooty":
        return (
            provider_step(
                "tn_epass",
                "check_requirement",
                "Verify current destination permit rules",
            ),
        )

    return ()
