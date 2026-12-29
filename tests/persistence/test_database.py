import sqlite3

import pytest

from govbridge.persistence.database import (
    connect_database,
    default_database_path,
    transaction,
)
from govbridge.persistence.migration import (
    MigrationError,
    migrate,
    schema_version,
)


def test_default_path(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert default_database_path() == (tmp_path / "GovBridge" / "govbridge.db")


def test_connection_configuration(tmp_path):
    path = tmp_path / "data" / "test.db"

    with connect_database(path) as db:
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert db.execute("PRAGMA recursive_triggers").fetchone()[0] == 1

        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"

        assert db.execute("PRAGMA synchronous").fetchone()[0] == 2

    assert path.exists()


def test_migration(tmp_path):
    with connect_database(tmp_path / "test.db") as db:
        assert schema_version(db) == 0
        assert migrate(db) == 16

        tables = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }

        assert "workflows" in tables
        assert "workflow_revisions" in tables
        assert "audit_events" in tables


def test_migration_idempotency(tmp_path):
    with connect_database(tmp_path / "test.db") as db:
        assert migrate(db) == 16
        assert migrate(db) == 16


def test_restart_persistence(tmp_path):
    path = tmp_path / "test.db"

    with connect_database(path) as db:
        migrate(db)

    with connect_database(path) as db:
        assert schema_version(db) == 16


def test_future_schema_rejected(tmp_path):
    with connect_database(tmp_path / "test.db") as db:
        db.execute("PRAGMA user_version = 999")

        with pytest.raises(MigrationError):
            migrate(db)


def test_transaction_commit(tmp_path):
    with connect_database(tmp_path / "test.db") as db:
        with transaction(db):
            db.execute("CREATE TABLE example (id INTEGER)")
            db.execute("INSERT INTO example VALUES (1)")

        assert db.execute("SELECT COUNT(*) FROM example").fetchone()[0] == 1


def test_transaction_rollback(tmp_path):
    with connect_database(tmp_path / "test.db") as db:
        db.execute("CREATE TABLE example (id INTEGER)")

        with pytest.raises(RuntimeError), transaction(db):
            db.execute("INSERT INTO example VALUES (1)")
            raise RuntimeError("Synthetic failure")

        assert db.execute("SELECT COUNT(*) FROM example").fetchone()[0] == 0


def test_foreign_key_enforcement(tmp_path):
    with connect_database(tmp_path / "test.db") as db:
        migrate(db)

        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "INSERT INTO workflow_revisions VALUES (?, ?, ?, ?, ?)",
                ("missing", 1, "{}", "a" * 64, "test"),
            )


def test_invalid_workflow_state(tmp_path):
    with connect_database(tmp_path / "test.db") as db:
        migrate(db)

        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "INSERT INTO workflows VALUES (?, ?, ?, ?, ?)",
                ("w1", "owner1", "INVALID", "test", "test"),
            )


def test_connection_closed(tmp_path):
    with connect_database(tmp_path / "test.db") as db:
        pass

    with pytest.raises(sqlite3.ProgrammingError):
        db.execute("SELECT 1")
