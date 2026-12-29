# M6.9 restart findings

Focused restart regressions cover reopening the SQLite database before
recovering an interrupted `DISPATCHING` attempt and re-checking authorization
at that boundary.

The ordinary interrupted attempt survives a close/reopen and is moved to
`RECONCILIATION_REQUIRED`. The authorization regression currently exposes a
production gap: `recover_interrupted_dispatch` does not revalidate the
approval/action binding before persisting reconciliation evidence. A revoked
approval can therefore advance after restart. The test is intentionally red
until recovery performs the same authorization checks as dispatch.

Verification: `python -m pytest tests/persistence/test_interrupted_dispatch_restart.py`
