from graphlib import CycleError, TopologicalSorter

from govbridge.capabilities import capabilities

from .graph import DependencyPlan
from .intent import IntentModel, assess_intent


class PlanValidationError(ValueError):
    pass


class ValidatedGraph(IntentModel):
    order: tuple[str, ...]
    batches: tuple[tuple[str, ...], ...]


def validate_plan(plan: DependencyPlan) -> ValidatedGraph:
    if assess_intent(plan.intent).status != "READY":
        raise PlanValidationError("Incomplete citizen intent")

    ids = [step.id for step in plan.steps]

    if len(ids) != len(set(ids)):
        raise PlanValidationError("Duplicate step IDs")

    known = set(ids)
    graph = {}

    for step in plan.steps:
        dependencies = set(step.dependencies)

        if len(dependencies) != len(step.dependencies):
            raise PlanValidationError("Duplicate dependencies")

        if not dependencies.issubset(known):
            raise PlanValidationError("Unknown dependency")

        if step.id in dependencies:
            raise PlanValidationError("Self dependency")

        if step.kind == "provider":
            if step.operation is None:
                raise PlanValidationError("Missing provider operation")

            capability = capabilities(
                step.operation.provider,
                step.operation.operation,
            )

            if capability.mode != "ASSISTED":
                raise PlanValidationError("Unsupported operation")

            if not step.requires_approval:
                raise PlanValidationError("Approval required")

        elif step.operation is not None:
            raise PlanValidationError("Unexpected provider operation")

        graph[step.id] = dependencies

    sorter = TopologicalSorter(graph)

    try:
        sorter.prepare()
    except CycleError as error:
        raise PlanValidationError("Dependency cycle") from error

    order = []
    batches = []

    while sorter.is_active():
        ready = tuple(sorted(sorter.get_ready()))
        batches.append(ready)
        order.extend(ready)
        sorter.done(*ready)

    return ValidatedGraph(
        order=tuple(order),
        batches=tuple(batches),
    )
