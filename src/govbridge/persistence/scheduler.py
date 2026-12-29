import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import BoundedSemaphore
from time import perf_counter_ns
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .consent import check_context
from .database import connect_database, transaction
from .executor import ExecutionResult, execute_claimed_operation
from .integrity import verify_graph
from .repository import get_workflow
from .transitions import AuthorizationRequired

MAX_WORKERS = 3
WORKER_SLOTS = BoundedSemaphore(MAX_WORKERS)


class ScheduledAttempt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    attempt_id: str
    step_id: str


class WorkerResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    attempt_id: str
    step_id: str
    status: Literal["RECORDED", "DENIED", "ERROR"]
    started_ns: int
    finished_ns: int
    result: ExecutionResult | None = None


class BatchResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    workflow_id: str
    revision: int
    workers: tuple[WorkerResult, ...]
    max_workers: Literal[3] = 3


def discover_claims(
    db: sqlite3.Connection,
    workflow_id: str,
    owner_id: str,
    revision: int = 1,
) -> tuple[ScheduledAttempt, ...]:
    with transaction(db):
        check_context(db, workflow_id, owner_id, revision)

        workflow = get_workflow(db, workflow_id, owner_id)

        if workflow["state"] != "EXECUTING":
            raise AuthorizationRequired("Workflow is not executing")

        verify_graph(db, workflow_id, owner_id, revision)

        rows = db.execute(
            """
            SELECT e.id, e.step_id
            FROM execution_attempts AS e
            JOIN workflow_steps AS s
              ON s.workflow_id = e.workflow_id
             AND s.revision = e.revision
             AND s.step_id = e.step_id
            WHERE e.workflow_id = ?
              AND e.revision = ?
              AND e.actor_id = ?
              AND e.state = 'CLAIMED'
              AND s.state = 'RUNNING'
              AND s.kind = 'provider'
              AND s.requires_approval = 1
              AND NOT EXISTS (
                  SELECT 1
                  FROM step_dependencies AS d
                  JOIN workflow_steps AS parent
                    ON parent.workflow_id = d.workflow_id
                   AND parent.revision = d.revision
                   AND parent.step_id = d.depends_on
                  WHERE d.workflow_id = e.workflow_id
                    AND d.revision = e.revision
                    AND d.step_id = e.step_id
                    AND parent.state != 'COMPLETED'
              )
            ORDER BY e.claimed_at, e.step_id
            LIMIT ?
            """,
            (
                workflow_id,
                revision,
                owner_id,
                MAX_WORKERS,
            ),
        ).fetchall()

        return tuple(
            ScheduledAttempt(
                attempt_id=row["id"],
                step_id=row["step_id"],
            )
            for row in rows
        )


def run_worker(
    path: Path,
    workflow_id: str,
    owner_id: str,
    revision: int,
    attempt: ScheduledAttempt,
) -> WorkerResult:
    with WORKER_SLOTS:
        started = perf_counter_ns()
        result = None

        try:
            with connect_database(path) as db:
                result = execute_claimed_operation(
                    db,
                    workflow_id,
                    owner_id,
                    attempt.attempt_id,
                    revision,
                )

            status = "RECORDED"

        except AuthorizationRequired:
            status = "DENIED"

        except Exception:  # noqa: BLE001
            status = "ERROR"

        return WorkerResult(
            attempt_id=attempt.attempt_id,
            step_id=attempt.step_id,
            status=status,
            started_ns=started,
            finished_ns=perf_counter_ns(),
            result=result,
        )


def execute_batch(
    path: Path,
    workflow_id: str,
    owner_id: str,
    revision: int = 1,
) -> BatchResult:
    with connect_database(path) as db:
        attempts = discover_claims(db, workflow_id, owner_id, revision)

    if not attempts:
        return BatchResult(
            workflow_id=workflow_id,
            revision=revision,
            workers=(),
        )

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [
            pool.submit(
                run_worker,
                path,
                workflow_id,
                owner_id,
                revision,
                attempt,
            )
            for attempt in attempts
        ]

        workers = tuple(future.result() for future in futures)

    return BatchResult(
        workflow_id=workflow_id,
        revision=revision,
        workers=workers,
    )
