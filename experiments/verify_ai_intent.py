from govbridge.planning.ai_intent import interpret_ai
from govbridge.planning.gemini import GeminiClient

client = GeminiClient()

requests = [
    (
        (
            "Find the cheapest journey from Bangalore to Ooty "
            "on 2099-01-15 for two passengers. "
            "Compare bus and train. Budget is Rs 3000."
        ),
        "READY",
    ),
    (
        "I want to travel to Ooty.",
        "NEEDS_CLARIFICATION",
    ),
    (
        "Help me apply for a business loan.",
        "INVALID",
    ),
]

for text, expected in requests:
    print("\nREQUEST:", text)

    result = interpret_ai(
        text,
        client,
        allow_external=True,
    )

    print(result.model_dump_json(indent=2))

    assert result.status == expected
    assert result.actionable is False

    if expected == "READY":
        constraints = result.intent.constraints

        assert constraints.origin == "blr"
        assert constraints.destination == "ooty"
        assert constraints.passengers == 2
        assert constraints.budget_minor == 300000
        assert constraints.travel == "both"
        assert constraints.preference == "cheapest"
        assert str(constraints.departure_date) == "2099-01-15"

    print("PASSED")

print("\nALL LIVE INTENT TESTS PASSED")
