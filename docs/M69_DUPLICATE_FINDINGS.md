# M6.9 duplicate and restart findings

## Scope

M6.9.6 exercises durable claim replay after a process restart. M6.9.7 checks
that replay remains owner-scoped and cannot create a second execution attempt.
The tests use the synthetic KSRTC capability only; no provider request or
government transaction is made.

## Evidence

`tests/persistence/test_duplicate_restart_e2e.py` closes and reopens the
SQLite connection between scheduler invocations. A committed claim is resumed
by its original attempt ID. The second invocation discovers no claim, and the
instrumented adapter is called exactly once. The database retains one attempt
and one dispatch plus one handoff audit event.

The owner-scope case confirms that a different owner cannot inspect or replay
the attempt and that the stored attempt is unchanged.

## Limitations

This is local persistence evidence, not proof of external provider idempotency.
Interrupted dispatch reconciliation, provider-side status lookup, and
historical audit authenticity remain separate concerns. Any unknown external
outcome must remain pending for human reconciliation.

## Verification record

Targeted command and UTC timing are recorded in the agent handoff/activity log
by the coordinator after execution in the shared workspace.
