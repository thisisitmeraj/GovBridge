from concurrent.futures import ThreadPoolExecutor
from time import perf_counter_ns

from .ai_agents import (
    assess_documents,
    assess_permit,
    assess_transport,
)
from .assessment import AgentAssessment
from .attribution import track_usage
from .coordinator import PlanningResult, WorkerActivity
from .graph import DependencyPlan, PlanStep
from .intent import CitizenIntent, assess_intent
from .llm import LLMClient, LLMError
from .resources import InferenceBudget, LimitedClient
from .travel_policy import validate_travel_plan
from .usage import UsageSnapshot
from .validator import PlanValidationError


class AIPlanningResult(PlanningResult):
    assessments: tuple[AgentAssessment, ...]
    inference_calls: int
    agent_usage: dict[str, UsageSnapshot]


def run_ai_worker(name, worker, intent, client):
    started = perf_counter_ns()

    with track_usage() as tracker:
        result = worker(intent, client)

    finished = perf_counter_ns()

    activity = WorkerActivity(
        worker=name,
        started_ns=started,
        finished_ns=finished,
        proposed_steps=len(result.steps),
    )

    return result, activity, tracker.snapshot()


def coordinate_ai(
    intent: CitizenIntent,
    client: LLMClient,
    *,
    allow_external: bool = False,
) -> AIPlanningResult:
    if not allow_external:
        raise LLMError("External inference not authorized")

    if assess_intent(intent).status != "READY":
        raise PlanValidationError("Incomplete citizen intent")

    budget = InferenceBudget(max_calls=3)
    limited_client = LimitedClient(client, budget)

    workers = {
        "transport": assess_transport,
        "documents": assess_documents,
        "permit": assess_permit,
    }

    steps = []
    activity = []
    assessments = []
    agent_usage = {}

    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [
            pool.submit(
                run_ai_worker,
                name,
                worker,
                intent,
                limited_client,
            )
            for name, worker in workers.items()
        ]

        for future in futures:
            result, event, usage = future.result()

            steps.extend(result.steps)
            assessments.append(result.assessment)
            activity.append(event)
            agent_usage[event.worker] = usage

    steps.append(
        PlanStep(
            id="validate",
            kind="validation",
            dependencies=tuple(step.id for step in steps),
            reason="Validate AI planning proposals",
            requires_approval=False,
        )
    )

    steps.append(
        PlanStep(
            id="review",
            kind="review",
            dependencies=("validate",),
            reason="Citizen reviews AI-assisted plan",
        )
    )

    plan = DependencyPlan(
        intent=intent,
        steps=tuple(steps),
    )

    return AIPlanningResult(
        plan=plan,
        graph=validate_travel_plan(plan),
        activity=tuple(activity),
        assessments=tuple(assessments),
        inference_calls=budget.used,
        agent_usage=agent_usage,
    )
