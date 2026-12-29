import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def default_database_path() -> Path:
    local_data = os.environ.get("LOCALAPPDATA")

    if local_data:
        root = Path(local_data)
    else:
        root = Path.home() / ".local" / "share"

    return root / "GovBridge" / "govbridge.db"


@contextmanager
def connect_database(
    path: Path | None = None,
) -> Iterator[sqlite3.Connection]:
    database = path if path is not None else default_database_path()

    database.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        database,
        timeout=5.0,
        isolation_level=None,
    )

    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA recursive_triggers = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute("PRAGMA busy_timeout = 5000")

        yield connection

    finally:
        try:
            if connection.in_transaction:
                connection.rollback()
        except sqlite3.ProgrammingError:
            pass

        connection.close()


@contextmanager
def transaction(
    connection: sqlite3.Connection,
) -> Iterator[sqlite3.Connection]:
    connection.execute("BEGIN IMMEDIATE")

    try:
        yield connection
        connection.commit()

    except BaseException:
        connection.rollback()
        raise
