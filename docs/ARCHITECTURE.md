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

## Approved orchestration framework

Custom Python orchestration was approved on 11 December 2026.
Use deterministic dependency graphs, bounded concurrency and
application-controlled SQLite persistence.

LangGraph remains an experimental reference.

## Structured citizen intent

The planning layer validates travel constraints, normalizes
locations and identifies missing information.

Deterministic extraction provides an experimental baseline.
All interpreted requests remain non-actionable.
Optional Gemini planning is implemented. Durable execution remains future work.

## M5 implemented planning architecture

Citizen input passes through structured intent extraction,
clarification, specialized planning workers, deterministic
dependency validation and citizen review.

The deterministic baseline requires no external inference.

Optional Gemini inference uses schema-validated structured
outputs through a replaceable LLM client interface.

Three specialized workers cover transport, documents and
permits. AI proposals are restricted to allowed candidates.
The deterministic validator remains authoritative.

The AI coordinator limits logical inference calls to three
per planning run. A shared process-level semaphore limits
concurrent inference through the limited client to three.

Transient HTTP failures use bounded retries.
Usage accounting records aggregate and per-agent token
metadata, HTTP attempts and unknown usage.

Planning results and activity measurements are currently
in-memory. They are not durable execution events.

Connected and document/permit dependency graphs have
synthetic acceptance coverage. Automatic connected-route
generation and evidence-based document requirements
remain outstanding.

The REST planning endpoints expose deterministic planning
only. No model can authorize or execute transactions.

## M6 implemented durable execution architecture

The persistence layer uses SQLite with versioned migrations,
foreign keys, WAL, FULL synchronous mode and recursive triggers.

Workflow revisions and dependency graphs are persisted with
immutable operation identities.

Execution follows this sequence:

1. Validate the persisted workflow and dependency graph.
2. Preview and approve the exact assisted action.
3. Atomically consume approval and claim the operation.
4. Revalidate authorization immediately before dispatch.
5. Invoke the permitted assisted adapter.
6. Persist handoff evidence or reconciliation-required state.
7. Obtain citizen acknowledgement of the handoff.
8. Validate local evidence and confirm citizen review.
9. Finalize local workflow completion.

The scheduler supports up to three concurrent workers.
Dependencies and authorization remain deterministic gates.

Successful audit events share the transaction of their
associated business mutation. Authorization denials are
recorded separately after rollback.

Audit records use explicit field allowlists, owner-scoped
pagination, reference constraints and replacement protection.

Schema version 16 is verified.

Local workflow completion does not prove external service
completion. Durable execution is implemented internally;
restart recovery and REST integration remain outstanding.

## M7 recovery and replanning

The policy layer classifies local observations as transient, permanent, unavailable, authorization-related, uncertain or requiring citizen action. Only the owner-scoped SQLite progress read retries BUSY/LOCKED (three attempts total). Dispatch, reconciliation and compensation have no retry loop. Reconciliation correlates provider, operation key, reference digest and event ID, retaining separate payment, issuance, cancellation and refund states. Conflicting or untrusted evidence yields UNKNOWN. Labelled fixtures are the only source of simulated resolutions.

A reported disruption and position produce a proposal from the synthetic transport catalogue. Deterministic search applies time, mode, transfer, party size and budget constraints before ranking. The graph validator checks the full proposal, including the final citizen review. A citizen reviews a hash of the workflow, revision, revised graph, affected steps and complete alternative. Accepting the proposal creates a new immutable revision. Every provider action needs a fresh approval of its own action hash.

Supersession enters REPLANNING, persists the validated graph and enters AWAITING_APPROVAL atomically. Claims, interrupted dispatches and unresolved outcomes block replacement. Previous approvals and execution evidence retain their original revision and meaning. An assisted handoff can establish only local preparation. The existing reconciliation audit event records uncertainty for both a failed adapter and interrupted dispatch. Decisions use the persisted attempt state, so the shared reason remains sufficient for execution safety. It does not distinguish the two causes in audit analysis.
