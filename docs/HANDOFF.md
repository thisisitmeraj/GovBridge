# Handoff

## Current checkpoint

M0-M4 accepted.
M5 implementation and scoped verification complete.
M5 accepted by owner on 12 December 2026.

## Latest verification

- Backend regression: 433/433 passed.
- Internal planning: 146/146 passed.
- Planning API: 26/26 passed.
- Planning security: 25/25 passed.
- Final acceptance scenarios: 12/12 passed.
- Ruff lint: passed.
- Runtime deterministic planning API: passed.
- Frontend verification remains from M4.

## Orchestration evidence

Custom Python orchestration approved on 11 December 2026.

The comparative experiment recorded approximately 71 percent
lower final RSS than LangGraph under its synthetic workload.

See experiments/orchestration/RESULTS.md for methodology
and limitations.

## Live AI evidence

Gemini structured output and citizen intent extraction verified
using synthetic inputs.

Final concurrent planning experiment:

- Specialized AI workers: 3.
- Logical inference calls: 3.
- HTTP attempts: 6.
- Successful responses: 3.
- Failed attempts: 3.
- Reported prompt tokens: 359.
- Reported output tokens: 198.
- Reported total tokens: 557.
- Attempts with unknown token usage: 3.
- Total elapsed time: 8.836 seconds.
- Three-worker overlap: 2.057 seconds.

Overlap demonstrates client-side concurrent activity.
Reported tokens do not establish complete billable usage.

## Limitations

- All government integrations remain assisted-only.
- No authorized production or sandbox provider API access.
- Synthetic inventory remains separate from assisted operations.
- Automatic connected-route generation remains outstanding.
- Document and permit acceptance graphs are synthetic.
- No automatic document retrieval or permit submission.
- AI planning is internal; REST planning is deterministic.
- Planning activity and usage accounting are not persisted.
- Durable approvals, execution and recovery are unimplemented.
- Full authentication and security audit remain outstanding.
- Starlette TestClient dependency warning remains.
- Development performed manually without parallel coding agents.

## Next milestone

M6: Durable workflow execution.

M6 approved to begin.

1. Inspect persistence requirements and existing dependencies.
2. Design versioned SQLite migrations.
3. Persist workflow revisions and dependency graphs.
4. Implement explicit workflow and step state transitions.
5. Bind approvals to actor, scope and immutable payload.
6. Implement atomic work claims and stable operation keys.
7. Persist redacted execution events.
8. Verify restart recovery and authorization rejection.
9. Preserve assisted-only provider boundaries.

Do not commit, push or perform external transactions
without explicit owner approval.
