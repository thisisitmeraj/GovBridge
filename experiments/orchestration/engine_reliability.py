import os

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

from reliability import GRAPH, authorize, validate_graph

TASKS = ("transport", "documents", "permit")


def custom_engine(approved, fail):
    events = []
    validate_graph(GRAPH)

    def worker(name):
        authorize(name)

        if name == fail:
            raise RuntimeError("Injected failure")

        events.append(name)

    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(worker, TASKS))
    except RuntimeError:
        return "FAILED", events

    events.append("validate")

    if not approved:
        return "AWAITING_APPROVAL", events

    authorize("submit", approved)
    events.append("submit")

    return "COMPLETED", events


def langgraph_engine(approved, fail):
    from langgraph.graph import END, START, StateGraph

    events = []
    validate_graph(GRAPH)

    class State(TypedDict):
        approved: bool

    def make_worker(name):
        def worker(state):
            authorize(name)

            if name == fail:
                raise RuntimeError("Injected failure")

            events.append(name)
            return {}

        return worker

    def validate(state):
        events.append("validate")
        return {}

    def submit(state):
        authorize("submit", state["approved"])
        events.append("submit")
        return {}

    def route(state):
        return "submit" if state["approved"] else END

    graph = StateGraph(State)

    for name in TASKS:
        graph.add_node(name, make_worker(name))
        graph.add_edge(START, name)

    graph.add_node("validate", validate)
    graph.add_node("submit", submit)

    graph.add_edge(list(TASKS), "validate")
    graph.add_conditional_edges("validate", route)
    graph.add_edge("submit", END)

    app = graph.compile()

    try:
        app.invoke(
            {"approved": approved},
            config={"max_concurrency": 3},
        )
    except RuntimeError:
        return "FAILED", events

    status = "COMPLETED" if approved else "AWAITING_APPROVAL"

    return status, events


def verify(name, engine):
    print(f"\nEngine: {name}")

    status, events = engine(False, None)
    assert status == "AWAITING_APPROVAL"
    assert "submit" not in events
    assert set(TASKS).issubset(events)
    print("Approval pause: PASSED")

    status, events = engine(True, None)
    assert status == "COMPLETED"
    assert events.count("submit") == 1

    for task in TASKS:
        assert events.index(task) < events.index("validate")

    assert events.index("validate") < events.index("submit")
    print("Approved execution: PASSED")
    print("Dependency ordering: PASSED")

    for task in TASKS:
        status, events = engine(True, task)
        assert status == "FAILED"
        assert "validate" not in events
        assert "submit" not in events

    print("Worker failure isolation: PASSED")
    print("Dependent action blocking: PASSED")


if __name__ == "__main__":
    verify("Custom", custom_engine)
    verify("LangGraph", langgraph_engine)
