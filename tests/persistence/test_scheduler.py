from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import sleep

import pytest
import test_concurrent_claims as fixtures

from govbridge.persistence import consent, executor
from govbridge.persistence.claims import claim_operation
from govbridge.persistence.database import connect_database
from govbridge.persistence.repository import WorkflowNotFound
from govbridge.persistence.scheduler import (
    discover_claims,
    execute_batch,
)
from govbridge.persistence.transitions import AuthorizationRequired

OWNER = "owner1"

STEPS = (
    "ksrtc_search_routes",
    "tnstc_setc_search_routes",
    "irctc_search_routes",
    "tn_epass_check_requirement",
)

base_workflow = fixtures.workflow


@pytest.fixture(name="prepared")
def fixture_prepared(request):
    return request.getfixturevalue("base_workflow")


def prepare_claims(prepared, steps):
    path, wid = prepared
    claims = []

    with connect_database(path) as db:
        for step in steps:
            fixtures.prepare_step(db, wid, step)
            aid = fixtures.approve(db, wid, step)

            claims.append(claim_operation(db, wid, OWNER, step, aid))

    return claims


def run_batch(prepared):
    path, wid = prepared

    return execute_batch(path, wid, OWNER)


def test_three_parallel_workers(prepared, monkeypatch):
    prepare_claims(prepared, STEPS[:3])

    barrier = Barrier(3)
    original = executor.execute_operation

    def synchronized(operation):
        barrier.wait(timeout=15)
        sleep(0.1)
        return original(operation)

    monkeypatch.setattr(
        executor,
        "execute_operation",
        synchronized,
    )

    batch = run_batch(prepared)

    assert len(batch.workers) == 3

    assert all(
        worker.status == "RECORDED" and worker.result.state == "AWAITING_USER"
        for worker in batch.workers
    )

    overlap = min(worker.finished_ns for worker in batch.workers) - max(
        worker.started_ns for worker in batch.workers
    )

    assert overlap > 0

    print(f"Three-worker overlap: {overlap / 1_000_000:.3f} ms")


def test_batch_limit(prepared):
    prepare_claims(prepared, STEPS)

    first = run_batch(prepared)
    second = run_batch(prepared)
    third = run_batch(prepared)

    assert len(first.workers) == 3
    assert len(second.workers) == 1
    assert len(third.workers) == 0


def test_unclaimed_steps_not_executed(prepared):
    prepare_claims(prepared, STEPS[:1])

    batch = run_batch(prepared)

    assert len(batch.workers) == 1

    path, wid = prepared

    with connect_database(path) as db:
        count = db.execute(
            """
            SELECT COUNT(*)
            FROM execution_attempts
            WHERE workflow_id = ?
            """,
            (wid,),
        ).fetchone()[0]

    assert count == 1


def test_wrong_owner(prepared):
    prepare_claims(prepared, STEPS[:1])

    path, wid = prepared

    with pytest.raises(WorkflowNotFound):
        execute_batch(path, wid, "other_owner")


def test_expired_claim(prepared, monkeypatch):
    prepare_claims(prepared, STEPS[:1])

    monkeypatch.setattr(consent, "current_epoch", lambda: 1060)

    batch = run_batch(prepared)

    assert len(batch.workers) == 1
    assert batch.workers[0].status == "DENIED"
    assert batch.workers[0].result is None


def test_worker_failure_isolated(prepared, monkeypatch):
    prepare_claims(prepared, STEPS[:3])

    original = executor.execute_operation

    def selective_failure(operation):
        if operation.provider == "ksrtc":
            raise RuntimeError("Synthetic failure")

        return original(operation)

    monkeypatch.setattr(
        executor,
        "execute_operation",
        selective_failure,
    )

    batch = run_batch(prepared)

    states = [worker.result.state for worker in batch.workers]

    assert states.count("AWAITING_USER") == 2
    assert states.count("RECONCILIATION_REQUIRED") == 1


def test_concurrent_batches_no_duplicate(prepared, monkeypatch):
    prepare_claims(prepared, STEPS[:3])

    original = executor.execute_operation
    calls = []
    lock = Lock()

    def tracked(operation):
        with lock:
            calls.append(operation.provider)

        sleep(0.05)

        return original(operation)

    monkeypatch.setattr(executor, "execute_operation", tracked)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run_batch, prepared) for _ in range(2)]

        for future in futures:
            future.result()

    assert len(calls) == 3
    assert len(set(calls)) == 3

    path, wid = prepared

    with connect_database(path) as db:
        count = db.execute(
            """
            SELECT COUNT(*)
            FROM execution_evidence AS evidence
            JOIN execution_attempts AS attempt
              ON attempt.id = evidence.attempt_id
            WHERE attempt.workflow_id = ?
            """,
            (wid,),
        ).fetchone()[0]

    assert count == 3


def test_process_worker_limit(prepared, monkeypatch):
    prepare_claims(prepared, STEPS)

    original = executor.execute_operation
    lock = Lock()

    active = 0
    peak = 0

    def tracked(operation):
        nonlocal active, peak

        with lock:
            active += 1
            peak = max(peak, active)

        try:
            sleep(0.1)
            return original(operation)

        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(executor, "execute_operation", tracked)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run_batch, prepared) for _ in range(2)]

        for future in futures:
            future.result()

    run_batch(prepared)

    assert 1 <= peak <= 3
    assert active == 0

    print(f"Peak active adapter workers: {peak}")


def test_discovery_is_read_only(prepared):
    prepare_claims(prepared, STEPS[:3])

    path, wid = prepared

    with connect_database(path) as db:
        before = db.total_changes

        claims = discover_claims(db, wid, OWNER)

        assert len(claims) == 3
        assert db.total_changes == before


def test_inactive_workflow(prepared):
    prepare_claims(prepared, STEPS[:1])

    path, wid = prepared

    with connect_database(path) as db:
        db.execute(
            "UPDATE workflows SET state = 'FAILED' WHERE id = ?",
            (wid,),
        )

    with pytest.raises(AuthorizationRequired):
        run_batch(prepared)


def test_wrong_revision(prepared):
    prepare_claims(prepared, STEPS[:1])

    path, wid = prepared

    with pytest.raises(AuthorizationRequired):
        execute_batch(path, wid, OWNER, revision=2)
