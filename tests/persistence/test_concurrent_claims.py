from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter_ns

import pytest

from govbridge.persistence import consent
from govbridge.persistence.approval import (
    grant_approval,
    preview_action,
)
from govbridge.persistence.claims import (
    DuplicateClaim,
    claim_operation,
)
from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import create_workflow
from govbridge.persistence.states import StepState, WorkflowState
from govbridge.persistence.transitions import (
    transition_step,
    transition_workflow,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints

OWNER = "owner1"
STEP = "ksrtc_search_routes"


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(consent, "current_epoch", lambda: 1000)

    path = tmp_path / "concurrent.db"

    intent = CitizenIntent(
        goal="Travel from Bengaluru to Ooty",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-15",
            travel="both",
        ),
    )

    with connect_database(path) as db:
        migrate(db)

        wid = create_workflow(db, OWNER, coordinate(intent).plan)

        transition_workflow(
            db,
            wid,
            OWNER,
            WorkflowState.VALIDATED,
            WorkflowState.AWAITING_APPROVAL,
        )

    return path, wid


def prepare_step(db, wid, step):
    transition_step(
        db,
        wid,
        OWNER,
        step,
        StepState.PENDING,
        StepState.AWAITING_APPROVAL,
    )


def approve(db, wid, step):
    preview = preview_action(db, wid, OWNER, step)

    return grant_approval(
        db,
        wid,
        OWNER,
        step,
        preview["action_hash"],
        60,
    )


def compete(path, wid, requests):
    barrier = Barrier(len(requests))

    def worker(request):
        step, aid = request

        with connect_database(path) as db:
            started = perf_counter_ns()

            barrier.wait(timeout=15)

            try:
                result = claim_operation(db, wid, OWNER, step, aid)

                status = "CLAIMED"
                attempt_id = result.attempt_id

            except DuplicateClaim:
                status = "DUPLICATE"
                attempt_id = None

            finished = perf_counter_ns()

            return {
                "status": status,
                "attempt_id": attempt_id,
                "started": started,
                "finished": finished,
            }

    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        results = list(pool.map(worker, requests))

    overlap = min(item["finished"] for item in results) - max(
        item["started"] for item in results
    )

    assert overlap > 0

    print(f"Workers: {len(requests)}, overlap: {overlap / 1_000_000:.3f} ms")

    return results


@pytest.mark.parametrize("workers", [2, 3])
def test_same_approval_concurrent_claim(workflow, workers):
    path, wid = workflow

    with connect_database(path) as db:
        prepare_step(db, wid, STEP)
        aid = approve(db, wid, STEP)

    results = compete(
        path,
        wid,
        [(STEP, aid)] * workers,
    )

    statuses = [item["status"] for item in results]

    assert statuses.count("CLAIMED") == 1
    assert statuses.count("DUPLICATE") == workers - 1

    with connect_database(path) as db:
        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1

        assert (
            db.execute(
                "SELECT COUNT(*) FROM approvals WHERE consumed_at IS NOT NULL"
            ).fetchone()[0]
            == 1
        )


def test_distinct_approvals_same_operation(workflow):
    path, wid = workflow

    with connect_database(path) as db:
        prepare_step(db, wid, STEP)

        approvals = [approve(db, wid, STEP) for _ in range(3)]

    results = compete(
        path,
        wid,
        [(STEP, aid) for aid in approvals],
    )

    statuses = [item["status"] for item in results]

    assert statuses.count("CLAIMED") == 1
    assert statuses.count("DUPLICATE") == 2

    with connect_database(path) as db:
        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 1

        assert (
            db.execute(
                "SELECT COUNT(*) FROM approvals WHERE consumed_at IS NOT NULL"
            ).fetchone()[0]
            == 1
        )

        assert (
            db.execute(
                "SELECT COUNT(*) FROM approvals WHERE consumed_at IS NULL"
            ).fetchone()[0]
            == 2
        )


def test_independent_operations_concurrent_claims(
    workflow,
):
    path, wid = workflow

    steps = [
        "ksrtc_search_routes",
        "tnstc_setc_search_routes",
        "irctc_search_routes",
    ]

    requests = []

    with connect_database(path) as db:
        for step in steps:
            prepare_step(db, wid, step)

            requests.append((step, approve(db, wid, step)))

    results = compete(path, wid, requests)

    assert all(item["status"] == "CLAIMED" for item in results)

    assert len({item["attempt_id"] for item in results}) == 3

    with connect_database(path) as db:
        assert db.execute("SELECT COUNT(*) FROM execution_attempts").fetchone()[0] == 3

        assert (
            db.execute(
                "SELECT COUNT(DISTINCT operation_key) FROM execution_attempts"
            ).fetchone()[0]
            == 3
        )

        assert (
            db.execute(
                "SELECT COUNT(*) FROM approvals WHERE consumed_at IS NOT NULL"
            ).fetchone()[0]
            == 3
        )

        assert (
            db.execute(
                "SELECT COUNT(*) FROM workflow_steps WHERE state = 'RUNNING'"
            ).fetchone()[0]
            == 3
        )
