from time import perf_counter

from govbridge.planning.ai_coordinator import coordinate_ai
from govbridge.planning.gemini import GeminiClient
from govbridge.planning.intent import CitizenIntent, TravelConstraints
from govbridge.planning.llm import LLMError

intent = CitizenIntent(
    goal="Synthetic interstate journey",
    domain="travel",
    constraints=TravelConstraints(
        origin="Bengaluru",
        destination="Ooty",
        departure_date="2099-01-15",
        travel="both",
        passengers=2,
        budget_minor=300000,
        preference="cheapest",
    ),
)

client = GeminiClient()
started = perf_counter()

try:
    result = coordinate_ai(
        intent,
        client,
        allow_external=True,
    )
except LLMError as error:
    print("Planning failed:", error)
    print(client.usage.snapshot().model_dump_json(indent=2))
    raise SystemExit(1) from None

elapsed = perf_counter() - started

print("\nAGENT EXECUTION REPORT")

for event in result.activity:
    duration = (event.finished_ns - event.started_ns) / 1e9

    usage = result.agent_usage[event.worker]

    print(f"\nWorker: {event.worker}")
    print(f"Duration: {duration:.3f}s")
    print(f"Proposed steps: {event.proposed_steps}")
    print(f"API attempts: {usage.attempts}")
    print(f"Input tokens: {usage.prompt_tokens}")
    print(f"Output tokens: {usage.output_tokens}")
    print(f"Reported total tokens: {usage.total_tokens}")
    print(f"Unknown usage: {usage.unknown_usage_attempts}")

overlap = (
    max(
        0,
        min(e.finished_ns for e in result.activity)
        - max(e.started_ns for e in result.activity),
    )
    / 1e9
)

print("\nAI ASSESSMENTS")

for assessment in result.assessments:
    print(f"\nWorker: {assessment.worker}")
    print(f"Assessment: {assessment.assessment}")
    print(f"Reason: {assessment.reason}")
    print(f"Verified: {assessment.verified}")

total = client.usage.snapshot()

print("\nRESOURCE SUMMARY")
print(f"Execution time: {elapsed:.3f}s")
print(f"Worker overlap: {overlap:.3f}s")
print(f"Logical calls: {result.inference_calls}")
print(total.model_dump_json(indent=2))

print("\nVALIDATED PLAN")

for step in result.plan.steps:
    print(step.id, "| Dependencies:", step.dependencies)

assert len(result.assessments) == 3
assert len(result.agent_usage) == 3
assert len(result.plan.steps) == 6
assert result.inference_calls == 3
assert 3 <= total.attempts <= 9
assert overlap > 0
assert result.plan.actionable is False

for field in type(total).model_fields:
    assert sum(
        getattr(usage, field) for usage in result.agent_usage.values()
    ) == getattr(total, field)

assert all(not assessment.verified for assessment in result.assessments)

print("\nLIVE AI VERIFICATION PASSED")
