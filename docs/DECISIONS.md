# Architecture decisions â€¢ 8 December 2026

The [approved baseline](PROJECT_CONTEXT.md) governs scope. Record changes here with their evidence and consequences.

| Decision | Rationale and revisit condition |
|---|---|
| One local modular monolith, React/TypeScript/Vite client and Python/FastAPI server | The approved client supersedes the original template proposal. A same-origin development proxy keeps the backend private to loopback. Split services only for measured isolation or scaling needs. |
| SQLite first | Keep storage operations behind a narrow persistence boundary. Introduce versioned migrations with the first schema, test upgrades on copied fixtures and verify backup restoration. Keep domain types independent of SQLite. Evaluate PostgreSQL when concurrent writes or multiple hosts warrant it. |
| Deterministic execution and durable approvals | The planner proposes typed steps. The executor owns authorization, arithmetic, transitions and external effects. No model or graph framework can override those gates. |
| Adopt custom Python orchestration | Owner approved on 11 December 2026. Experiments demonstrated concurrent execution, approval gating, failure blocking and local restart recovery with approximately 71% lower final RSS than LangGraph. See [experimental results](../experiments/orchestration/RESULTS.md). Revisit if workflow complexity warrants it. |
| Deliver a narrow journey early | Verify provider permissions first. Take one supported operation from intent through evidence and a visible outcome. Use an official handoff when blocked. Limit synthetic cases to contracts and controlled evaluation. |
| Keep development logs separate from future application telemetry | Native worker evidence belongs in AGENT_LOG. The future citizen interface reads authorized application events only. |

M1 has no database schema, AI runtime, external provider calls or credential requirement.

## M5 planning decisions - 12 December 2026

- Retain deterministic orchestration as the authority for
  dependency validation and future execution.
- Use Gemini behind a replaceable structured-output client.
- Preserve a deterministic baseline without external inference.
- Use three specialized planning workers with bounded concurrency.
- Restrict model proposals to known provider capabilities.
- Track logical calls separately from HTTP attempts.
- Record unknown token usage rather than assuming zero consumption.
- Expose deterministic planning through REST endpoints first.
- Defer external AI access through the citizen API until
  authorization and privacy boundaries are implemented.
- Keep all planning results non-actionable.
- Treat synthetic dependency graphs as structural evidence,
  not proof of real journey feasibility.

## M6 implementation decisions - 25 December 2026

| Decision | Rationale and boundary |
|---|---|
| SQLite schema version 16 | Incremental migrations preserve existing data and support tested upgrades. |
| Immutable operation identity | Bind approvals and claims to exact reviewed actions. |
| Atomic approval consumption | Prevent concurrent duplicate local claims. |
| Dispatch-time revalidation | Reject stale authorization before adapter invocation. |
| Assisted-only execution | Preserve provider authorization boundaries. |
| Maximum three execution workers | Bound resource consumption on the target laptop. |
| Explicit local completion | Never equate a handoff with an external transaction. |
| Transactional success auditing | Roll back business mutations if required audit insertion fails. |
| Separate denial auditing | Preserve rejection semantics after business rollback. |
| Explicit audit field allowlist | Prevent accidental disclosure through future schema changes. |
| Recursive triggers and logical replacement guards | Prevent tested SQLite replacement paths from rewriting audit history. |
| Preserve published Git history | Do not rewrite the earlier incorrectly labelled GovBridge commit. |

Verification: 1251 backend tests passed, including 22 audit
replacement tests. These are scoped engineering results,
not proof of production security or external transaction safety.

## M7 implementation decisions - 30 December 2026

| Decision | Rationale and boundary |
|---|---|
| Retry local progress reads only | Avoid blind retries of consequential operations. |
| Separate reconciliation outcomes | Payment success does not establish ticket issuance or refund success. |
| Synthetic recovery catalogue | Preserve honest provider-access boundaries. |
| Atomic immutable revisions | Prevent stale approvals and concurrent replacement races. |
| Conservative historical evidence retention | Do not copy completion states without validated authorization and evidence. |
| Proposal-only compensation | Never inherit authority from the original operation. |

Automatic completion-state inheritance is deferred pending a dedicated evidence-reuse design.
These decisions were accepted by the owner on 30 December 2026.
