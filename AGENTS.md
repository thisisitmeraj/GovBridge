# Working on GovBridge

Start with [project context](docs/PROJECT_CONTEXT.md) for approved scope and status, then [handoff](docs/HANDOFF.md) for the next action. Read only the relevant contracts and callers. Keep backend changes in `src/govbridge`, UI in `frontend/`. Prefer one working vertical slice, small reversible changes and existing dependencies. Preserve all five candidates. Use the capability registry for operation permissions. Unknown pairs stay unavailable.

Follow [security boundaries](docs/SECURITY.md) throughout. No remote repository creation, commits, pushes, external transactions or government submissions without explicit owner approval. Never fabricate capabilities or bypass provider controls.

## Skill routing

Slash labels below are project shorthand. Use the named installed skills when available and applicable. The remaining guidance is local instruction, with no executable slash commands installed by this file.

| Label | Route |
| --- | --- |
| /lean | Ponytail. Limit context, batch mechanical checks, use scripts and cheaper models where available. Report only measured costs. |
| /swarm | dispatching-parallel-agents and the dispatch rules below |
| /architect | brainstorming for unresolved designs. Record trade-offs in [decisions](docs/DECISIONS.md). |
| /plan | writing-plans and [task graph](docs/TASK_GRAPH.md) |
| /test | test-driven-development and verification-before-completion |
| /debug | systematic-debugging |
| /review | ponytail-review. Have a separate reviewer examine regressions and authorization boundaries. |
| /research | Date primary evidence, separate observations from inference and identify unknowns. |
| /api | Record eligibility, scopes, limits, test access and mode per operation in [integrations](docs/INTEGRATIONS.md). |
| /interoperability | Use [contracts](docs/API_CONTRACTS.md). Keep provider formats behind adapters. |
| /agentic | Validate proposed plans and tools against capabilities and policy before execution. |
| /recovery | Follow the durable execution rules in [security](docs/SECURITY.md). |
| /secaudit | Trace sensitive flows and exercise the negative cases there. |
| /benchmark | Use the [evaluation protocol](docs/EVALUATION.md). |
| /checkpoint | Update canonical status, execution evidence and a short handoff with state, blockers and next actions. |

## Dispatch and acceptance

- The coordinator owns shared decisions, contracts, integration and review. Before launch assign each task an ID, worker ID (bind the runtime ID on launch), objective, dependencies, exclusive files, minimum context, input/output contracts, acceptance criteria and verification commands.
- Launch ready independent work together within verified capacity (three workers plus coordinator here). Prefer isolated worktrees when supported. Otherwise enforce disjoint writes. Send shared changes to the coordinator. Reuse free workers for ready tasks. Avoid recursive dispatch. If unavailable, document the limitation and follow dependency order.
- Workers return targeted checks, changes and gaps. In [activity history](docs/AGENT_LOG.md) record actual IDs, UTC start/end, overlap, status, files, commands, results and failures. Never infer concurrency from assigned roles.
- Coordinator inspects changes and runs integrated checks against the [roadmap](docs/ROADMAP.md). Report unresolved issues and seek milestone acceptance. Only owner approval changes a pending milestone to accepted.

## M1 verification

1. Follow [setup and commands](README.md) in a clean local environment. Record runtime and dependency versions, run targeted smoke tests, then the full tests, Ruff, applicable frontend lint/type checks and production build.
2. Start both development servers. Check direct `GET /health` status and body against the contract. Confirm the frontend request reaches the backend and displays success. Record how each was observed. Stop test servers when finished unless needed.
3. Inspect `git status --short --ignored`, `git ls-files` and staged changes. Check exclusions with `git check-ignore -v` on local secrets, environments and generated output. Inspect tracked **and proposed** files for credentials and personal data without copying values into reports. An empty index alone proves little.
4. Resolve documentation links, compare scope, paths, modes and status across canonical files, verify overlapping worker intervals and record skipped checks. Record acceptance only on owner approval.
