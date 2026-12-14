import sqlite3

import pytest

from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate
from govbridge.persistence.repository import (
    WorkflowIntegrityError,
    WorkflowNotFound,
    canonical_json,
    create_workflow,
    get_workflow,
    list_steps,
    load_plan,
)
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints


@pytest.fixture
def plan():
    intent = CitizenIntent(
        goal="Compare travel from Bengaluru to Ooty",
        domain="travel",
        constraints=TravelConstraints(
            origin="Bengaluru",
            destination="Ooty",
            departure_date="2099-01-15",
            travel="both",
        ),
    )

    return coordinate(intent).plan


@pytest.fixture
def db(tmp_path):
    with connect_database(tmp_path / "test.db") as connection:
        migrate(connection)
        yield connection


def test_canonical_json():
    assert canonical_json({"b": 2, "a": 1}) == canonical_json({"a": 1, "b": 2})


def test_create_workflow(db, plan):
    workflow_id = create_workflow(db, "owner1", plan)

    workflow = get_workflow(db, workflow_id, "owner1")

    assert workflow["state"] == "VALIDATED"
    assert workflow["owner_id"] == "owner1"


def test_plan_roundtrip(db, plan):
    workflow_id = create_workflow(db, "owner1", plan)

    assert load_plan(db, workflow_id, "owner1") == plan


def test_steps_persisted(db, plan):
    workflow_id = create_workflow(db, "owner1", plan)

    steps = list_steps(db, workflow_id, "owner1")

    assert len(steps) == len(plan.steps)
    assert all(step["state"] == "PENDING" for step in steps)


def test_dependencies_persisted(db, plan):
    workflow_id = create_workflow(db, "owner1", plan)

    rows = db.execute(
        "SELECT step_id, depends_on FROM step_dependencies WHERE workflow_id = ?",
        (workflow_id,),
    ).fetchall()

    expected = {
        (step.id, dependency) for step in plan.steps for dependency in step.dependencies
    }

    assert {tuple(row) for row in rows} == expected


def test_operation_keys_unique(db, plan):
    first = create_workflow(db, "owner1", plan)
    second = create_workflow(db, "owner1", plan)

    keys = [row[0] for row in db.execute("SELECT operation_key FROM workflow_steps")]

    assert first != second
    assert len(keys) == len(set(keys))


@pytest.mark.parametrize(
    "reader",
    [get_workflow, load_plan, list_steps],
)
def test_cross_owner_denied(db, plan, reader):
    workflow_id = create_workflow(db, "owner1", plan)

    with pytest.raises(WorkflowNotFound):
        reader(db, workflow_id, "owner2")


def test_empty_owner_rejected(db, plan):
    with pytest.raises(ValueError):
        create_workflow(db, " ", plan)


def test_missing_workflow(db):
    with pytest.raises(WorkflowNotFound):
        get_workflow(db, "missing", "owner1")


def test_plan_integrity(db, plan):
    workflow_id = create_workflow(db, "owner1", plan)

    # Simulate privileged database tampering.
    db.execute("DROP TRIGGER immutable_revision_update")

    db.execute(
        "UPDATE workflow_revisions SET plan_hash = ?",
        ("0" * 64,),
    )

    with pytest.raises(WorkflowIntegrityError):
        load_plan(db, workflow_id, "owner1")


def test_atomic_creation_rollback(db, plan):
    db.execute(
        """
        CREATE TRIGGER synthetic_failure
        BEFORE INSERT ON step_dependencies
        BEGIN
            SELECT RAISE(ABORT, 'Synthetic failure');
        END
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        create_workflow(db, "owner1", plan)

    for table in (
        "workflows",
        "workflow_revisions",
        "workflow_steps",
        "step_dependencies",
    ):
        assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_restart_persistence(tmp_path, plan):
    path = tmp_path / "test.db"

    with connect_database(path) as db:
        migrate(db)
        workflow_id = create_workflow(db, "owner1", plan)

    with connect_database(path) as db:
        assert load_plan(db, workflow_id, "owner1") == plan
        assert len(list_steps(db, workflow_id, "owner1")) == len(plan.steps)
