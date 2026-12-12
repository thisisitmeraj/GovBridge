import os

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TypedDict


def connect(path):
    db = sqlite3.connect(path)

    db.execute("""
        CREATE TABLE IF NOT EXISTS workflow (
            id TEXT PRIMARY KEY,
            approved INTEGER NOT NULL DEFAULT 0
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS effects (
            id TEXT PRIMARY KEY
        )
    """)

    db.execute("""
        INSERT OR IGNORE INTO workflow(id)
        VALUES ('journey')
    """)

    db.commit()
    return db


def approved(db):
    return bool(
        db.execute("""
        SELECT approved FROM workflow
        WHERE id = 'journey'
    """).fetchone()[0]
    )


def submit(db):
    with db:
        if not approved(db):
            raise PermissionError("Approval required")

        db.execute("""
            INSERT OR IGNORE INTO effects(id)
            VALUES ('journey-submit')
        """)


def custom(path, action):
    with connect(path) as db:
        if action == "start":
            print("AWAITING_APPROVAL")

        elif action == "approve":
            with db:
                db.execute("""
                    UPDATE workflow SET approved = 1
                    WHERE id = 'journey'
                """)

        elif action == "resume":
            if not approved(db):
                print("AWAITING_APPROVAL")
                return

            submit(db)
            print("COMPLETED")


def langgraph(path, action):
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Command, interrupt

    class State(TypedDict):
        completed: bool

    with connect(path) as db:
        if action == "approve":
            with db:
                db.execute("""
                    UPDATE workflow SET approved = 1
                    WHERE id = 'journey'
                """)
            return

        def gate(state):
            if not approved(db):
                interrupt("Approval required")

            if not approved(db):
                raise PermissionError("Approval required")

            return {}

        def execute(state):
            submit(db)
            return {"completed": True}

        graph = StateGraph(State)
        graph.add_node("approval", gate)
        graph.add_node("submit", execute)

        graph.add_edge(START, "approval")
        graph.add_edge("approval", "submit")
        graph.add_edge("submit", END)

        config = {"configurable": {"thread_id": "journey"}}

        with SqliteSaver.from_conn_string(str(path) + ".checkpoint") as saver:
            app = graph.compile(checkpointer=saver)

            if action == "start":
                app.invoke({"completed": False}, config)

            elif action == "resume":
                if not approved(db):
                    print("AWAITING_APPROVAL")
                    return

                snapshot = app.get_state(config)

                if not snapshot.values.get("completed"):
                    app.invoke(
                        Command(resume=True),
                        config,
                    )
                else:
                    submit(db)

            snapshot = app.get_state(config)

            print(
                "COMPLETED" if snapshot.values.get("completed") else "AWAITING_APPROVAL"
            )


def verify(engine):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "workflow.db"

        def run(action):
            result = subprocess.run(
                [
                    sys.executable,
                    __file__,
                    engine,
                    str(path),
                    action,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip()

        def count_effects():
            db = connect(path)
            try:
                return db.execute("SELECT COUNT(*) FROM effects").fetchone()[0]
            finally:
                db.close()

        print(f"\nEngine: {engine}")

        assert run("start") == "AWAITING_APPROVAL"
        assert count_effects() == 0
        print("Persistent approval pause: PASSED")

        assert run("resume") == "AWAITING_APPROVAL"
        assert count_effects() == 0
        print("Unauthorized restart blocked: PASSED")

        run("approve")

        assert run("resume") == "COMPLETED"
        assert count_effects() == 1
        print("Approved restart recovery: PASSED")

        assert run("resume") == "COMPLETED"
        assert run("resume") == "COMPLETED"
        assert count_effects() == 1
        print("Duplicate effect prevention: PASSED")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        verify("custom")
        verify("langgraph")
    else:
        engine, path, action = sys.argv[1:]

        if engine == "custom":
            custom(path, action)
        elif engine == "langgraph":
            langgraph(path, action)
        else:
            raise ValueError("Unknown engine")
