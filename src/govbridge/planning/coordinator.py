from concurrent.futures import ThreadPoolExecutor
from time import perf_counter_ns

from .agents import document_agent, permit_agent, transport_agent
from .graph import DependencyPlan, PlanStep
from .intent import CitizenIntent, IntentModel, assess_intent
from .travel_policy import validate_travel_plan
from .validator import PlanValidationError, ValidatedGraph


class WorkerActivity(IntentModel):
    worker: str
    started_ns: int
    finished_ns: int
    proposed_steps: int


class PlanningResult(IntentModel):
    plan: DependencyPlan
    graph: ValidatedGraph
    activity: tuple[WorkerActivity, ...]


def run_worker(name, worker, intent):
    started = perf_counter_ns()
    steps = worker(intent)
    finished = perf_counter_ns()

    return steps, WorkerActivity(
        worker=name,
        started_ns=started,
        finished_ns=finished,
        proposed_steps=len(steps),
    )


def coordinate(intent: CitizenIntent) -> PlanningResult:
    if assess_intent(intent).status != "READY":
        raise PlanValidationError("Incomplete citizen intent")

    workers = {
        "transport": transport_agent,
        "documents": document_agent,
        "permit": permit_agent,
    }

    steps = []
    activity = []

    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [
            pool.submit(run_worker, name, worker, intent)
            for name, worker in workers.items()
        ]

        for future in futures:
            proposed, event = future.result()
            steps.extend(proposed)
            activity.append(event)

    steps.append(
        PlanStep(
            id="validate",
            kind="validation",
            dependencies=tuple(step.id for step in steps),
            reason="Combine and validate proposed checks",
            requires_approval=False,
        )
    )

    steps.append(
        PlanStep(
            id="review",
            kind="review",
            dependencies=("validate",),
            reason="Citizen reviews the proposed journey",
        )
    )

    plan = DependencyPlan(
        intent=intent,
        steps=tuple(steps),
    )

    return PlanningResult(
        plan=plan,
        graph=validate_travel_plan(plan),
        activity=tuple(activity),
    )
