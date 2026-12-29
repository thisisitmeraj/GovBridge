import sqlite3

import pytest

from govbridge.persistence.database import connect_database
from govbridge.persistence.execution_lock import (
    ExecutionLockError,
    database_identity,
    lock_path,
)

ATTEMPT = "a" * 32


def test_database_identity(tmp_path):
    path = tmp_path / "test.db"

    with connect_database(path) as db:
        assert database_identity(db) == path.resolve()


def test_reopened_database_identity(tmp_path):
    path = tmp_path / "test.db"

    with connect_database(path) as db:
        first = database_identity(db)

    with connect_database(path) as db:
        second = database_identity(db)

    assert first == second


def test_independent_database_identity(tmp_path):
    with (
        connect_database(tmp_path / "first.db") as first,
        connect_database(tmp_path / "second.db") as second,
    ):
        assert database_identity(first) != database_identity(second)


def test_memory_database_rejected():
    db = sqlite3.connect(":memory:")

    try:
        with pytest.raises(ExecutionLockError):
            database_identity(db)
    finally:
        db.close()


def test_connection_lock_path(tmp_path):
    path = tmp_path / "test.db"

    with connect_database(path) as db:
        assert lock_path(
            database_identity(db),
            ATTEMPT,
        ) == lock_path(path, ATTEMPT)


def test_attached_database_not_used(tmp_path):
    path = tmp_path / "main.db"
    attached = tmp_path / "attached.db"

    with connect_database(path) as db:
        db.execute(
            "ATTACH DATABASE ? AS secondary",
            (str(attached),),
        )

        assert database_identity(db) == path.resolve()
