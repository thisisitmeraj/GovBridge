import shutil
import sqlite3

import pytest

from govbridge.persistence import migration
from govbridge.persistence.database import connect_database


@pytest.fixture
def migration_dir(tmp_path, monkeypatch):
    directory = tmp_path / "migrations"

    shutil.copytree(migration.MIGRATIONS, directory)

    monkeypatch.setattr(migration, "MIGRATIONS", directory)

    return directory


def snapshot(db):
    return [
        tuple(row)
        for row in db.execute(
            "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
        )
    ]


def test_failed_upgrade_rollback(tmp_path, migration_dir):
    with connect_database(tmp_path / "test.db") as db:
        assert migration.migrate(db) == 16

        before = snapshot(db)

        (migration_dir / "017_failure.sql").write_text(
            "CREATE TABLE temporary_test (id INTEGER);"
            "INSERT INTO missing_table VALUES (1);",
            encoding="utf-8",
        )

        with pytest.raises(sqlite3.OperationalError):
            migration.migrate(db)

        assert migration.schema_version(db) == 16
        assert snapshot(db) == before
        assert not db.in_transaction


def test_incomplete_migration_rollback(tmp_path, migration_dir):
    with connect_database(tmp_path / "test.db") as db:
        migration.migrate(db)

        before = snapshot(db)

        (migration_dir / "017_incomplete.sql").write_text(
            "CREATE TABLE temporary_test (id INTEGER);CREATE TABLE incomplete",
            encoding="utf-8",
        )

        with pytest.raises(migration.MigrationError):
            migration.migrate(db)

        assert migration.schema_version(db) == 16
        assert snapshot(db) == before


def test_multiple_pending_migrations_rollback(tmp_path, migration_dir):
    with connect_database(tmp_path / "test.db") as db:
        migration.migrate(db)

        before = snapshot(db)

        (migration_dir / "017_valid.sql").write_text(
            "CREATE TABLE temporary_test (id INTEGER);",
            encoding="utf-8",
        )

        (migration_dir / "018_failure.sql").write_text(
            "INSERT INTO missing_table VALUES (1);",
            encoding="utf-8",
        )

        with pytest.raises(sqlite3.OperationalError):
            migration.migrate(db)

        assert migration.schema_version(db) == 16
        assert snapshot(db) == before


@pytest.mark.parametrize(
    "filename",
    [
        "invalid.sql",
        "018_gap.sql",
        "016_duplicate.sql",
    ],
)
def test_invalid_migration_sequence(tmp_path, migration_dir, filename):
    with connect_database(tmp_path / "test.db") as db:
        migration.migrate(db)

        before = snapshot(db)

        (migration_dir / filename).write_text(
            "CREATE TABLE temporary_test (id INTEGER);",
            encoding="utf-8",
        )

        with pytest.raises(migration.MigrationError):
            migration.migrate(db)

        assert migration.schema_version(db) == 16
        assert snapshot(db) == before


def test_retry_after_failed_migration(tmp_path, migration_dir):
    path = tmp_path / "test.db"

    with connect_database(path) as db:
        migration.migrate(db)

        pending = migration_dir / "017_retry.sql"

        pending.write_text(
            "CREATE TABLE temporary_test (id INTEGER);"
            "INSERT INTO missing_table VALUES (1);",
            encoding="utf-8",
        )

        with pytest.raises(sqlite3.OperationalError):
            migration.migrate(db)

    pending.write_text(
        "CREATE TABLE temporary_test (id INTEGER);"
        "INSERT INTO temporary_test VALUES (42);",
        encoding="utf-8",
    )

    with connect_database(path) as db:
        assert migration.migrate(db) == 17

        assert db.execute("SELECT id FROM temporary_test").fetchone()[0] == 42

        assert migration.migrate(db) == 17


def test_existing_data_survives_failed_upgrade(tmp_path, migration_dir):
    path = tmp_path / "test.db"

    with connect_database(path) as db:
        migration.migrate(db)

        db.execute("CREATE TABLE synthetic_data (id INTEGER)")

        db.execute("INSERT INTO synthetic_data VALUES (42)")

        (migration_dir / "017_failure.sql").write_text(
            "DELETE FROM synthetic_data;INSERT INTO missing_table VALUES (1);",
            encoding="utf-8",
        )

        with pytest.raises(sqlite3.OperationalError):
            migration.migrate(db)

    with connect_database(path) as db:
        assert migration.schema_version(db) == 16

        assert db.execute("SELECT id FROM synthetic_data").fetchone()[0] == 42
