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
            ("w1", "owner1", "EXECUTING", "test", "test"),
        )

        connection.execute(
            "INSERT INTO workflow_revisions VALUES (?, ?, ?, ?, ?)",
            ("w1", 1, "{}", "a" * 64, "test"),
        )

        connection.execute(
            "INSERT INTO workflow_steps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "w1",
                1,
                "step1",
                "provider",
                "RUNNING",
                "{}",
                1,
                "operation-key",
                "test",
                "test",
            ),
        )

        connection.execute(
            "INSERT INTO approvals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "a1",
                "w1",
                1,
                "step1",
                "owner1",
                "a" * 64,
                "b" * 64,
                "{}",
                100,
                200,
                None,
                150,
            ),
        )

        yield connection


def insert_attempt(db, **changes):
    values = {
        "id": "attempt1",
        "workflow_id": "w1",
        "revision": 1,
        "step_id": "step1",
        "actor_id": "owner1",
        "operation_key": "operation-key",
        "approval_id": "a1",
        "action_hash": "b" * 64,
        "attempt_number": 1,
        "state": "CLAIMED",
        "claimed_at": 150,
        "updated_at": 150,
        "outcome_code": None,
        "reconciliation_ref": None,
    }

    values.update(changes)

    db.execute(
        "INSERT INTO execution_attempts VALUES "
        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        tuple(values.values()),
    )


def test_attempt_persistence(db):
    insert_attempt(db)

    row = db.execute("SELECT * FROM execution_attempts").fetchone()

    assert row["state"] == "CLAIMED"
    assert row["approval_id"] == "a1"
    assert row["attempt_number"] == 1


def test_duplicate_claim_denied(db):
    insert_attempt(db)

    with pytest.raises(sqlite3.IntegrityError):
        insert_attempt(db, id="attempt2")


@pytest.mark.parametrize(
    "changes",
    [
        {"approval_id": "missing"},
        {"actor_id": "owner2"},
        {"workflow_id": "missing"},
        {"revision": 2},
        {"step_id": "missing"},
        {"operation_key": "different"},
        {"action_hash": "c" * 64},
        {"attempt_number": 2},
        {"state": "SUCCEEDED"},
        {"state": "INVALID"},
        {"claimed_at": 151},
        {"updated_at": 149},
    ],
)
def test_invalid_claim_denied(db, changes):
    with pytest.raises(sqlite3.IntegrityError):
        insert_attempt(db, **changes)


def test_inactive_workflow_denied(db):
    db.execute("UPDATE workflows SET state = 'CANCELLED'")

    with pytest.raises(sqlite3.IntegrityError):
        insert_attempt(db)


def test_step_not_running_denied(db):
    db.execute("UPDATE workflow_steps SET state = 'READY'")

    with pytest.raises(sqlite3.IntegrityError):
        insert_attempt(db)


def test_revoked_approval_denied(db):
    db.execute("UPDATE approvals SET revoked_at = 150")

    with pytest.raises(sqlite3.IntegrityError):
        insert_attempt(db)


def test_unconsumed_approval_denied(db):
    db.execute("DROP TRIGGER irreversible_approval_consumption")

    db.execute("UPDATE approvals SET consumed_at = NULL")

    with pytest.raises(sqlite3.IntegrityError):
        insert_attempt(db)


def test_stale_revision_denied(db):
    db.execute(
        "INSERT INTO workflow_revisions VALUES (?, ?, ?, ?, ?)",
        ("w1", 2, "{}", "a" * 64, "test"),
    )

    with pytest.raises(sqlite3.IntegrityError):
        insert_attempt(db)


def test_attempt_identity_immutable(db):
    insert_attempt(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE execution_attempts SET operation_key = 'changed'")


def test_attempt_replacement_denied(db):
    insert_attempt(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT OR REPLACE INTO execution_attempts SELECT * FROM execution_attempts"
        )


def test_attempt_deletion_denied(db):
    insert_attempt(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM execution_attempts")
