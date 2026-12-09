# Architecture decisions • 8 December 2026

The [approved baseline](PROJECT_CONTEXT.md) governs scope. Record changes here with their evidence and consequences.

| Decision | Rationale and revisit condition |
|---|---|
| One local modular monolith, React/TypeScript/Vite client and Python/FastAPI server | The approved client supersedes the original template proposal. A same-origin development proxy keeps the backend private to loopback. Split services only for measured isolation or scaling needs. |
| SQLite first | Keep storage operations behind a narrow persistence boundary. Introduce versioned migrations with the first schema, test upgrades on copied fixtures and verify backup restoration. Keep domain types independent of SQLite. Evaluate PostgreSQL when concurrent writes or multiple hosts warrant it. |
| Deterministic execution and durable approvals | The planner proposes typed steps. The executor owns authorization, arithmetic, transitions and external effects. No model or graph framework can override those gates. |
| Defer orchestration framework selection | Run the same small branching journey with a lightweight custom planner and LangGraph. Measure correctness, restart and approval behavior, memory, latency, dependency cost and implementation effort on this laptop. Record results before choosing. Reject any option that loses approvals or repeats effects. |
| Deliver a narrow journey early | Verify provider permissions first. Take one supported operation from intent through evidence and a visible outcome. Use an official handoff when blocked. Limit synthetic cases to contracts and controlled evaluation. |
| Keep development logs separate from future application telemetry | Native worker evidence belongs in AGENT_LOG. The future citizen interface reads authorized application events only. |

M1 has no database schema, AI runtime, external provider calls or credential requirement.
