# GovBridge

This is the canonical approved baseline. Linked specifications refine it. Record changes here and explain consequential choices in [Decisions](DECISIONS.md).

GovBridge is an agentic AI framework for cross-platform citizen service orchestration. It addresses fragmented government service delivery (SIH260129, Smart Automation) as an AIML Honours project and reproducible research contribution.

A citizen describes a goal, reviews a plan and can resume after interruptions across independent services. Travel is the first domain. The core must accommodate other domains without requiring a new execution engine.

## Approved scope

- Exactly five integration candidates are Karnataka KSRTC (jurisdiction assumed pending confirmation), TNSTC/SETC together, IRCTC, DigiLocker and Tamil Nadu e-pass. Preserve each even when blocked. [Integration evidence](INTEGRATIONS.md) governs permitted modes. No authorized project API access is established.
- Build a local-first modular monolith targeting an i5 laptop with 8 GB RAM and SSD. Use Python, FastAPI, Pydantic, HTTPX, React, TypeScript, Vite, SQLite with migration support, pytest and Ruff.
- [Architecture](ARCHITECTURE.md) separates AI proposals from deterministic, persistent execution. Custom Python orchestration approved on 11 December 2026 following comparative experiments.
- Deliver [requirements](REQUIREMENTS.md) in vertical slices. Check authorized feasibility first, use official handoffs when needed and reserve simulations for explicit test gaps. [Contracts](API_CONTRACTS.md) define boundaries.
- Enforce [security](SECURITY.md) and human control throughout. Use synthetic development data. No autonomous authorization, access bypass, invented results or unapproved external transactions.
- Compare fragmented navigation, deterministic orchestration, single-agent and multi-agent approaches under the [evaluation plan](EVALUATION.md). Keep experimental claims within the evidence.
- Follow [engineering rules](../AGENTS.md) and the [task graph](TASK_GRAPH.md). Use verified concurrent capacity when available, with exclusive file ownership and concise context. Record actual activity in the [agent log](AGENT_LOG.md).

## Milestone status

| Milestone | Status | Owner decision and boundary |
| --- | --- | --- |
| M0 | Done | Research and architecture approved. |
| M1 | Done | Engineering foundation accepted on 9 December 2026. |
| M2 | Done | Integration feasibility and first assisted journey workflow implemented and verified, subject to documented limitations. |
| M3 | Done | Owner accepted on 9 December 2026. All verification gates passed. |
| M4 | Done | Owner accepted on 11 December 2026. All verification gates passed. |
| M5 | Done | Owner accepted on 12 December 2026 with documented limitations. |
| M6 | Done | Owner accepted M6.9 and M6.10 on 26 December 2026 with documented limitations. |
| M7-M10 | Planned | See [Roadmap](ROADMAP.md). |

## M2 verification evidence

- Backend automated tests: 25/25 passed.
- Frontend smoke tests: 2/2 passed.
- Production frontend build: passed.
- TypeScript validation: passed.
- Ruff lint and formatting: passed.
- Browser rendering and local API connectivity: confirmed.
- Manual browser journey submission: not independently confirmed.
- Existing implementation committed and pushed at checkpoint `0f10323`.

## Current integration boundaries

- All five integration candidates remain within approved assisted-operation boundaries.
- Direct provider API operations remain unavailable.
- No authorized production API or sandbox credentials have been established.
- Unknown fares, availability and permit requirements must remain unknown.
- No external transactions, document retrieval or government submissions have been performed.
- IRCTC portal connectivity remains unverified following timed-out requests.

## M3 development scope

- Implement reusable provider-independent adapter interfaces.
- Implement adapters for all five approved integration candidates.
- Reuse the existing capability registry and enforce operation permissions before dispatch.
- Preserve separate TNSTC and SETC operator identities.
- Validate normalized requests and responses.
- Implement unsupported-operation and authorization-boundary tests.
- Prioritize authorized provider access and official sandbox feasibility.
- Preserve the existing journey workflow and regression tests.
- Update canonical documentation and stop for owner acceptance.

## Development workflow

Development currently proceeds manually using PowerShell and VS Code because Codex is unavailable.

- Follow dependency order and implement small, independently testable changes.
- Reuse existing code, dependencies and approved contracts.
- Run targeted tests before full regression verification.
- Do not claim parallel subagent execution when unavailable.
- Maintain concise checkpoints and reproducible verification evidence.
- Require explicit owner approval before commits, pushes, external transactions, provider outreach or government submissions.

Keep transient blockers and next actions in [Handoff](HANDOFF.md). Record consequential architectural changes in [Decisions](DECISIONS.md).

No milestone may be marked accepted without owner approval.
## M3 verification evidence

- Backend tests: 125/125 passed.
- Frontend smoke tests: 2/2 passed.
- Ruff lint and frontend typecheck/build passed.
- All five provider adapters implemented and contract-tested.
- TNSTC and SETC operator identities preserved.
- Central registry integrated into the journey endpoint.
- Unsupported operations fail closed.
- Invalid fields, inconsistent outcomes and capability mismatches rejected.
- Existing journey API response preserved.
- Manual implementation without parallel subagents.
- No authorized live or sandbox API access established.
- Owner accepted on 9 December 2026.

## M4 verification evidence

- Backend tests: 236/236 passed.
- Simulation API tests: 17/17 passed.
- Frontend smoke tests: 2/2 passed.
- Ruff lint, TypeScript and production build passed.
- Runtime health, provider discovery and simulation endpoints verified.
- Canonical transport models and terminal registry implemented.
- Three synthetic provider formats normalized.
- TNSTC and SETC operator identities preserved.
- Multimodal, interstate and overnight journeys tested.
- Infeasible transfers and sold-out journeys excluded.
- Unknown fares and unverified transfers preserved.
- Deterministic itinerary comparison implemented.
- Simulation results explicitly marked MOCK, SYNTHETIC and non-actionable.
- Existing assisted journey workflow preserved.
- No authorized provider API access established.
- Implementation performed manually without parallel subagents.
- Owner accepted on 11 December 2026.

## M5.1 verification evidence

- Custom Python orchestration approved by owner.
- Custom and LangGraph performance and reliability experiments passed.
- Persistent approval and local duplicate prevention tested across processes.
- Backend regression tests: 236/236 passed.
- Ruff lint and formatting passed.
- LangGraph remains an isolated experimental dependency.
- Full durable graph execution and external recovery remain pending.
- See [experimental results](../experiments/orchestration/RESULTS.md).

## M5 final verification evidence

- Backend regression: 433/433 tests passed.
- Internal planning tests: 146/146 passed.
- Planning API tests: 26/26 passed.
- Planning input security tests: 25/25 passed.
- Final acceptance scenarios: 12/12 passed.
- Structured citizen intent and clarification implemented.
- Deterministic dependency graph validation implemented.
- Transport, document and permit planning workers implemented.
- Gemini structured output integration verified using synthetic data.
- Three concurrent AI planning workers demonstrated.
- Bounded inference concurrency, retries and logical call budgets implemented.
- Aggregate and per-agent token accounting implemented.
- Intent and dependency planning REST endpoints verified at runtime.
- Direct, connected and document/permit dependency graphs tested.
- Consequential operations and approval bypass rejected.
- All generated plans remain non-actionable.
- Connected-journey acceptance uses manually constructed synthetic graphs.
- Automatic connected-route planning remains outstanding.
- No authorized government API access or external transactions.
- Durable execution and recovery remain future work.
- Owner accepted on 12 December 2026.

## M6.1-M6.8 verification evidence - 25 December 2026

- Backend regression: 1251/1251 passed.
- Regression duration: 682.45 seconds.
- Ruff lint passed; 168 files formatted.
- SQLite schema version: 16.
- Persistent workflow revisions and dependency graphs implemented.
- Explicit workflow and step state machines implemented.
- Scoped consent and immutable action approvals implemented.
- Atomic claims and stable operation keys implemented.
- Dispatch-time authorization revalidation implemented.
- Assisted execution and bounded concurrent scheduling implemented.
- Handoff acknowledgement, validation and citizen review implemented.
- Local workflow finalization and progress aggregation implemented.
- Persistent, owner-scoped and redacted audit logging implemented.
- Successful audit events share business mutation transactions.
- Authorization denial logging preserves the original rejection.
- Migration rollback and historical schema upgrades tested.
- Audit replacement vulnerability reproduced and mitigated.
- All six secondary audit uniqueness indexes tested.
- Replacement security regression: 22/22 passed.
- No external government transactions performed.
- M6.9 restart verification and M6.10 API integration are complete and owner accepted.
- M6.8 accepted by owner on 25 December 2026.

## M6.9 verification evidence

- M6.9.4g security regressions: 5/5 passed.
- M6.9.4h interrupted-dispatch restart regressions: 2/2 passed.
- M6.9.5 authorization revalidation after restart: passed, including revoked and expired approvals.
- M6.9.6 duplicate execution prevention: 2/2 passed.
- M6.9.7 end-to-end restart and security scenarios: included in the focused and full suites.
- Focused M6.9 checkpoint suite: 9/9 passed.
- Full backend regression: 1327/1327 passed.
- Full regression duration: 1540.05 seconds.
- Recovery revalidates current revision and historical approval/action binding inside the outcome transaction. Later expiry or revocation permits reconciliation without a new effect.
- Interrupted dispatch recovery never invokes a provider operation.
- Existing Starlette/httpx deprecation warning remains.
- M6.9 was accepted by the owner with documented limitations.

## M6.10 verification evidence

- Local bearer authentication derives a fixed server-side actor. Workflow routes enforce ownership through persistence.
- Typed workflow, consent, approval, execution, review, progress, audit and recovery endpoints are integrated.
- Recovery remains reconciliation-only. Assisted execution does not verify external completion.
- API targeted tests: 18/18 passed.
- Full backend regression: 1346/1346 passed in 626.53 seconds.
- One existing Starlette/httpx deprecation warning remains.
- M6.10 is verified and owner accepted. M7 verification is complete.

## M7 verification evidence - 30 December 2026

- Focused recovery tests: 60/60 passed in 7.27 seconds.
- Full backend regression: 1406/1406 passed in 290.07 seconds.
- Ruff lint and formatting passed across 174 Python files.
- Failure classification and bounded local read retries implemented.
- Synthetic reconciliation and duplicate callback handling implemented.
- Payment, issuance, cancellation, refund and rollback outcomes separated.
- Time-aware multimodal recovery alternatives implemented.
- Dependency-aware replanning and immutable revision supersession implemented.
- Stale approvals, duplicate handoffs and concurrent replacement protected.
- Completion snapshot consistency checked inside the revision transaction.
- Compensation remains proposal-only.
- Historical evidence retained; automatic completion-state inheritance deferred.
- No external provider transactions performed.
- M7 accepted by owner on 30 December 2026 with documented limitations.
