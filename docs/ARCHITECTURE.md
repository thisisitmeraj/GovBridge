# Architecture

The [approved stack](PROJECT_CONTEXT.md) runs locally as a modular monolith. The React client in `frontend/` uses FastAPI in `src/govbridge/` for health and the [M2 assisted journey](API_CONTRACTS.md). The registry resolves permitted handoffs locally. The rest of this design describes later slices.

## Boundaries and flow

1. The citizen interface collects goals, corrections, consent and approval. The API authenticates the actor, checks workflow ownership and validates typed requests with Pydantic.
2. Intent extraction and optional AI planning propose structured steps. A registry resolves operation capabilities and evidence. A deterministic validator rejects cycles, invalid inputs, missing permissions and unsupported modes.
3. A persistent executor schedules ready reads concurrently and gates effects on current authorization and exact reviewed parameters. Adapters isolate HTTPX calls, official handoffs and explicitly labelled fixtures behind [common contracts](API_CONTRACTS.md). The model cannot invoke arbitrary URLs or commit transactions.
4. Store workflow revisions, step dependencies, approvals, attempts, stable operation keys, references and redacted events in SQLite. Keep SQL behind persistence functions with versioned migrations, constraints and tested upgrades. Use short transactions and atomic claims. Consider PostgreSQL when measured contention or deployment needs justify it.
5. Persist intent before dispatch. After interruption reconcile unknown effects by reference or escalate. Retry only safe operations within bounded budgets. Compensation is a separately authorized business action. External providers cannot share a local database transaction.
6. Derive progress, activity and evaluation metrics from correlated events. Include actor kind, assignment, timestamps, outcome and safe error category. Keep document contents and credentials outside telemetry.

## Domain boundary

Travel owns stop identity, route matching, schedules, quote comparison, connection feasibility and recovery ranking. Its transport contract extends the generic adapter for all three transport candidates. Preserve operator-specific evidence and uncertainty. A journey groups independently tracked legs. Replan affected dependencies and invalidate approvals when material terms change. Document and permit steps exchange only consented fields. New domains register capabilities and schemas without changing execution rules.

## Open framework decision

Compare a small custom planner/executor integration with LangGraph using identical graphs, restart failures, approval pauses and tool permissions. Measure correctness, memory, latency, dependency cost and implementation effort. Adopt extra machinery only for demonstrated benefit. Keep durable effect handling under application control in either case.
