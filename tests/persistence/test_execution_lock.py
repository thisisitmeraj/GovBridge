import os
import subprocess
import sys
from pathlib import Path

import pytest

from govbridge.persistence.execution_lock import (
    ExecutionLockBusy,
    execution_lock,
    lock_path,
)

ATTEMPT = "a" * 32
OTHER = "b" * 32

CHILD = """
import os
import sys
from pathlib import Path

from govbridge.persistence.execution_lock import (
    ExecutionLockBusy,
    execution_lock,
)

path = Path(sys.argv[1])
attempt = sys.argv[2]

try:
    with execution_lock(path, attempt):
        os._exit(91)

except ExecutionLockBusy:
    os._exit(92)
"""


def child_process(path, attempt):
    root = Path(__file__).resolve().parents[2]

    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "src")

    return subprocess.run(
        [
            sys.executable,
            "-c",
            CHILD,
            str(path),
            attempt,
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_lock_acquisition(tmp_path):
    path = tmp_path / "test.db"

    with execution_lock(path, ATTEMPT):
        assert lock_path(path, ATTEMPT).exists()


def test_lock_contention(tmp_path):
    path = tmp_path / "test.db"

    with (
        execution_lock(path, ATTEMPT),
        pytest.raises(ExecutionLockBusy),
        execution_lock(path, ATTEMPT),
    ):
        pytest.fail("Duplicate lock acquired")


def test_independent_attempts(tmp_path):
    path = tmp_path / "test.db"

    with execution_lock(path, ATTEMPT), execution_lock(path, OTHER):
        assert lock_path(path, OTHER).exists()


def test_independent_databases(tmp_path):
    first = tmp_path / "first.db"
    second = tmp_path / "second.db"

    with execution_lock(first, ATTEMPT), execution_lock(second, ATTEMPT):
        assert lock_path(first, ATTEMPT) != lock_path(second, ATTEMPT)


def test_release_after_exception(tmp_path):
    path = tmp_path / "test.db"

    with pytest.raises(RuntimeError), execution_lock(path, ATTEMPT):
        raise RuntimeError("Synthetic failure")

    with execution_lock(path, ATTEMPT):
        assert lock_path(path, ATTEMPT).exists()


def test_cross_process_contention(tmp_path):
    path = tmp_path / "test.db"

    with execution_lock(path, ATTEMPT):
        result = child_process(path, ATTEMPT)

        assert result.returncode == 92, result.stderr


def test_process_crash_releases_lock(tmp_path):
    path = tmp_path / "test.db"

    result = child_process(path, ATTEMPT)

    assert result.returncode == 91, result.stderr

    with execution_lock(path, ATTEMPT):
        assert lock_path(path, ATTEMPT).exists()


def test_cross_process_independent_attempt(tmp_path):
    path = tmp_path / "test.db"

    with execution_lock(path, ATTEMPT):
        result = child_process(path, OTHER)

        assert result.returncode == 91, result.stderr


@pytest.mark.parametrize(
    "attempt",
    [
        "",
        "../outside",
        "a" * 31,
        "a" * 33,
        "g" * 32,
    ],
)
def test_invalid_attempt_identity(tmp_path, attempt):
    with pytest.raises(ValueError):
        lock_path(tmp_path / "test.db", attempt)


def test_canonical_database_path(tmp_path):
    path = tmp_path / "test.db"

    alternative = tmp_path / "folder" / ".." / "test.db"

    assert lock_path(path, ATTEMPT) == lock_path(alternative, ATTEMPT)
