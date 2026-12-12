from graphlib import TopologicalSorter

GRAPH = {
    "transport": set(),
    "documents": set(),
    "permit": set(),
    "validate": {"transport", "documents", "permit"},
    "submit": {"validate"},
}

ALLOWED = {
    "transport",
    "documents",
    "permit",
    "validate",
    "submit",
}


def validate_graph(graph):
    for task, dependencies in graph.items():
        if task not in ALLOWED:
            raise PermissionError(task)

        if not dependencies.issubset(graph):
            raise ValueError("Unknown dependency")

    return tuple(TopologicalSorter(graph).static_order())


def authorize(task, approved=False):
    if task not in ALLOWED:
        raise PermissionError(task)

    if task == "submit" and not approved:
        raise PermissionError("Approval required")


def verify_contracts():
    from graphlib import CycleError

    def expect_error(error, action):
        try:
            action()
        except error:
            return
        raise AssertionError(f"Expected {error.__name__}")

    order = validate_graph(GRAPH)

    assert order.index("validate") > order.index("transport")
    assert order.index("submit") > order.index("validate")

    expect_error(
        PermissionError,
        lambda: authorize("submit"),
    )

    authorize("submit", approved=True)

    expect_error(
        PermissionError,
        lambda: authorize("unknown"),
    )

    expect_error(
        ValueError,
        lambda: validate_graph({"transport": {"missing"}}),
    )

    expect_error(
        CycleError,
        lambda: validate_graph(
            {
                "transport": {"validate"},
                "validate": {"transport"},
            }
        ),
    )

    print("Dependency ordering: PASSED")
    print("Approval enforcement: PASSED")
    print("Permission denial: PASSED")
    print("Missing dependency rejection: PASSED")
    print("Cycle rejection: PASSED")


if __name__ == "__main__":
    verify_contracts()
