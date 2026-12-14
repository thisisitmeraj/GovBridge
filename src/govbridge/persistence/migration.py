import sqlite3
from pathlib import Path

from .database import transaction

MIGRATIONS = Path(__file__).parent / "migrations"


class MigrationError(RuntimeError):
    pass


def schema_version(connection: sqlite3.Connection) -> int:
    return connection.execute("PRAGMA user_version").fetchone()[0]


def migrate(connection: sqlite3.Connection) -> int:
    files = sorted(MIGRATIONS.glob("*.sql"))

    versions = []

    for file in files:
        prefix = file.stem.split("_", 1)[0]

        if not prefix.isdecimal():
            raise MigrationError("Invalid migration filename")

        versions.append(int(prefix))

    if versions != list(range(1, len(files) + 1)):
        raise MigrationError("Invalid migration sequence")

    with transaction(connection):
        current = schema_version(connection)

        if current > len(files):
            raise MigrationError("Database schema is newer than application")

        for version, file in zip(versions, files, strict=True):
            if version <= current:
                continue

            statement = ""

            for character in file.read_text(encoding="utf-8-sig"):
                statement += character

                if character == ";" and sqlite3.complete_statement(statement):
                    connection.execute(statement)
                    statement = ""

            if statement.strip():
                raise MigrationError("Incomplete migration statement")

            connection.execute(f"PRAGMA user_version = {version}")

        return schema_version(connection)
