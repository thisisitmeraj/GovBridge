import errno
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

if os.name == "nt":
    import msvcrt
elif os.name == "posix":
    import fcntl


class ExecutionLockBusy(RuntimeError):
    pass


class ExecutionLockError(RuntimeError):
    pass


def lock_path(database: Path, attempt_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", attempt_id):
        raise ValueError("Invalid attempt identity")

    database = database.resolve()

    return database.parent / f"{database.name}.locks" / f"{attempt_id}.lock"


def acquire(fd: int) -> None:
    try:
        if os.name == "nt":
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

        elif os.name == "posix":
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

        else:
            raise ExecutionLockError("Unsupported locking platform")

    except OSError as exc:
        if exc.errno in {
            errno.EACCES,
            errno.EAGAIN,
            errno.EDEADLK,
        }:
            raise ExecutionLockBusy("Execution attempt is locked") from exc

        raise ExecutionLockError("Execution lock acquisition failed") from exc


def release(fd: int) -> None:
    if os.name == "nt":
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

    elif os.name == "posix":
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def execution_lock(
    database: Path,
    attempt_id: str,
) -> Iterator[None]:
    path = lock_path(database, attempt_id)

    path.parent.mkdir(parents=True, exist_ok=True)

    flags = os.O_CREAT | os.O_RDWR

    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY

    fd = os.open(path, flags, 0o600)

    try:
        acquire(fd)

        try:
            yield
        finally:
            release(fd)

    finally:
        os.close(fd)


def database_identity(db: sqlite3.Connection) -> Path:
    for _, name, filename in db.execute("PRAGMA database_list"):
        if name == "main":
            if not filename:
                raise ExecutionLockError("Execution requires a persistent database")

            return Path(filename).resolve(strict=True)

    raise ExecutionLockError("Database identity unavailable")
