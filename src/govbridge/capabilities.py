"""Operation permissions backed by docs/INTEGRATIONS.md."""

from typing import Literal, Self

from pydantic import BaseModel, model_validator

Mode = Literal["LIVE", "SANDBOX", "ASSISTED", "MOCK", "UNAVAILABLE"]

_HANDOFFS = {
    (provider, operation): url
    for provider, url in {
        "ksrtc": "https://ksrtc.in/",
        "tnstc_setc": "https://www.tnstc.in/OTRSOnline/",
        "irctc": "https://www.irctc.co.in/",
    }.items()
    for operation in (
        "search_routes",
        "get_schedules",
        "quote_fare",
        "check_availability",
        "get_cancellation_policy",
        "book",
        "track_booking",
        "cancel",
    )
}
_HANDOFFS.update(
    {
        ("tnstc_setc", "track_refund"): "https://www.tnstc.in/OTRSOnline/",
        ("digilocker", "review_documents"): "https://www.digilocker.gov.in/",
        ("tn_epass", "check_requirement"): "https://nilgiris.nic.in/",
        ("tn_epass", "apply"): "https://epass.tnega.org/",
    }
)


class Capability(BaseModel, frozen=True, extra="forbid"):
    provider: str
    operation: str
    mode: Mode
    url: str | None = None

    @model_validator(mode="after")
    def validate_handoff(self) -> Self:
        if self.mode == "ASSISTED":
            approved = _HANDOFFS.get((self.provider, self.operation))
            if (
                not approved
                or not approved.startswith("https://")
                or self.url != approved
            ):
                raise ValueError("Unapproved handoff destination")
        elif self.url is not None:
            raise ValueError("Only assisted operations have handoff URLs")
        return self


REGISTRY = tuple(
    item
    for (provider, operation), url in _HANDOFFS.items()
    for item in (
        Capability(provider=provider, operation=operation, mode="ASSISTED", url=url),
        Capability(provider=provider, operation=f"api_{operation}", mode="UNAVAILABLE"),
    )
) + (
    Capability(
        provider="digilocker", operation="api_retrieve_document", mode="UNAVAILABLE"
    ),
    Capability(provider="tn_epass", operation="api_check_status", mode="UNAVAILABLE"),
)


def capabilities(provider: str, operation: str) -> Capability:
    """Resolve permissions from the registry, never from caller-supplied modes."""
    for item in REGISTRY:
        if item.provider == provider and item.operation == operation:
            return item
    return Capability(provider=provider, operation=operation, mode="UNAVAILABLE")
