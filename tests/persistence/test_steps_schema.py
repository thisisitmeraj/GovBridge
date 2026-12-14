import sqlite3

import pytest

from govbridge.persistence.database import connect_database
from govbridge.persistence.migration import migrate


@pytest.fixture
def db(tmp_path):
    with connect_database(tmp_path / "test.db") as connection:
        migrate(connection)

        connection.execute(
            "INSERT INTO workflows VALUES (?, ?, ?, ?, ?)",
            ("w1", "owner1", "VALIDATED", "test", "test"),
        )

        connection.execute(
            "INSERT INTO workflow_revisions VALUES (?, ?, ?, ?, ?)",
            ("w1", 1, "{}", "a" * 64, "test"),
        )

        yield connection


def insert_step(db, step_id, key=None):
    db.execute(
        "INSERT INTO workflow_steps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "w1",
            1,
            step_id,
            "validation",
            "PENDING",
            None,
            0,
            key or step_id,
            "test",
            "test",
        ),
    )


def test_step_persistence(db):
    insert_step(db, "validate")

    row = db.execute("SELECT * FROM workflow_steps").fetchone()

    assert row["step_id"] == "validate"
    assert row["state"] == "PENDING"


def test_duplicate_operation_key(db):
    insert_step(db, "first", "same-key")

    with pytest.raises(sqlite3.IntegrityError):
        insert_step(db, "second", "same-key")


def test_dependency_persistence(db):
    insert_step(db, "first")
    insert_step(db, "second")

    db.execute(
        "INSERT INTO step_dependencies VALUES (?, ?, ?, ?)",
        ("w1", 1, "second", "first"),
    )

    assert db.execute("SELECT COUNT(*) FROM step_dependencies").fetchone()[0] == 1


def test_missing_dependency_rejected(db):
    insert_step(db, "first")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO step_dependencies VALUES (?, ?, ?, ?)",
            ("w1", 1, "first", "missing"),
        )


def test_self_dependency_rejected(db):
    insert_step(db, "first")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO step_dependencies VALUES (?, ?, ?, ?)",
            ("w1", 1, "first", "first"),
        )


def test_step_contract_immutable(db):
    insert_step(db, "first")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE workflow_steps SET operation_key = ?",
            ("changed",),
        )


def test_state_update_supported(db):
    insert_step(db, "first")

    db.execute("UPDATE workflow_steps SET state = 'READY'")

    assert db.execute("SELECT state FROM workflow_steps").fetchone()[0] == "READY"


def test_invalid_state_rejected(db):
    insert_step(db, "first")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE workflow_steps SET state = 'INVALID'")


def test_provider_approval_required(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO workflow_steps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "w1",
                1,
                "provider_step",
                "provider",
                "PENDING",
                "{}",
                0,
                "provider-key",
                "test",
                "test",
            ),
        )


def test_revision_immutable(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE workflow_revisions SET plan_json = ?",
            ('{"changed":true}',),
        )


def test_dependency_immutable(db):
    insert_step(db, "first")
    insert_step(db, "second")

    db.execute(
        "INSERT INTO step_dependencies VALUES (?, ?, ?, ?)",
        ("w1", 1, "second", "first"),
    )

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM step_dependencies")
