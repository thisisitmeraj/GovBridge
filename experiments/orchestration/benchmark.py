import os

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

import argparse
import operator
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, TypedDict

import psutil

TASKS = ("transport", "documents", "permit")
DELAY = 0.2


def worker(name):
    start = time.perf_counter()
    time.sleep(DELAY)
    return {
        "task": name,
        "start": start,
        "end": time.perf_counter(),
    }


def validate(results):
    if sorted(r["task"] for r in results) != sorted(TASKS):
        raise ValueError("Incomplete or duplicate tasks")
    return results


def build_custom():
    def run():
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(worker, TASKS))
        return validate(results)

    return run


def build_langgraph():
    from langgraph.graph import END, START, StateGraph

    class State(TypedDict):
        results: Annotated[list, operator.add]

    def make_node(name):
        def node(state):
            return {"results": [worker(name)]}

        return node

    def validator(state):
        validate(state["results"])
        return {}

    graph = StateGraph(State)

    for name in TASKS:
        graph.add_node(name, make_node(name))
        graph.add_edge(START, name)

    graph.add_node("validate", validator)
    graph.add_edge(list(TASKS), "validate")
    graph.add_edge("validate", END)

    app = graph.compile()

    def run():
        result = app.invoke(
            {"results": []},
            config={"max_concurrency": 3},
        )
        return result["results"]

    return run


def benchmark(engine, rounds):
    process = psutil.Process()
    baseline = process.memory_info().rss

    start = time.perf_counter()
    builder = build_custom if engine == "custom" else build_langgraph
    run = builder()
    setup_ms = (time.perf_counter() - start) * 1000

    run()

    durations = []
    overlaps = []

    for _ in range(rounds):
        start = time.perf_counter()
        results = run()
        durations.append((time.perf_counter() - start) * 1000)

        overlap = min(r["end"] for r in results) - max(r["start"] for r in results)

        overlaps.append(max(0, overlap) * 1000)

    memory = process.memory_info().rss

    print(f"Engine: {engine}")
    print(f"Rounds: {rounds}")
    print(f"Setup: {setup_ms:.2f} ms")
    print(f"Median latency: {statistics.median(durations):.2f} ms")
    print(f"Mean latency: {statistics.mean(durations):.2f} ms")
    print(f"Minimum overlap: {min(overlaps):.2f} ms")
    print(f"Final RSS: {memory / 1048576:.2f} MiB")
    print(f"RSS increase: {(memory - baseline) / 1048576:.2f} MiB")
    print("Dependency validation: PASSED")
    print(
        "Concurrent execution:",
        "PASSED" if min(overlaps) > 0 else "FAILED",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", choices=["custom", "langgraph"])
    parser.add_argument("--rounds", type=int, default=20)
    args = parser.parse_args()

    if args.rounds < 1:
        parser.error("Rounds must be positive")

    benchmark(args.engine, args.rounds)
