import re

from .intent import CitizenIntent, TravelConstraints


def extract_intent(text: str) -> CitizenIntent:
    text = text.strip()

    if not text or len(text) > 2000:
        raise ValueError("Invalid citizen request")

    normalized = text.lower()
    fields = {}

    route = re.search(
        r"\bfrom\s+(.+?)\s+to\s+(.+?)(?=\s+(?:by|on|for|with)\b|[.!?]|$)",
        normalized,
    )

    if route:
        fields["origin"] = route.group(1).strip()
        fields["destination"] = route.group(2).strip()

    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", normalized)

    if len(dates) == 1:
        fields["departure_date"] = dates[0]

    bus = bool(re.search(r"\bbus\b", normalized))
    rail = bool(re.search(r"\b(?:train|rail)\b", normalized))

    if bus and rail:
        fields["travel"] = "both"
    elif bus:
        fields["travel"] = "bus"
    elif rail:
        fields["travel"] = "rail"

    return CitizenIntent(
        goal=text,
        domain="travel",
        constraints=TravelConstraints(**fields),
    )
