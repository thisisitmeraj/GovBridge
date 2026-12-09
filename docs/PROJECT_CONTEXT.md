# GovBridge

This is the canonical approved baseline. Linked specifications refine it. Record changes here and explain consequential choices in [Decisions](DECISIONS.md).

GovBridge is an agentic AI framework for cross-platform citizen service orchestration. It addresses fragmented government service delivery (SIH260129, Smart Automation) as an AIML Honours project and reproducible research contribution. A citizen describes a goal, reviews a plan and can resume after interruptions across independent services. Travel is the first domain. The core must accommodate other domains without a new execution engine.

## Approved scope

- Exactly five candidates are Karnataka KSRTC (jurisdiction assumed pending confirmation), TNSTC/SETC together, IRCTC, DigiLocker and Tamil Nadu e-pass. Preserve each even when blocked. [Integration evidence](INTEGRATIONS.md) governs permitted modes. No project API access is established.
- Build a local-first modular monolith for an i5 laptop with 8 GB RAM and SSD as the target. Use Python, FastAPI, Pydantic, HTTPX, React, TypeScript, Vite, SQLite with migration support, pytest and Ruff. [Architecture](ARCHITECTURE.md) separates AI proposals from deterministic, persistent execution. Compare LangGraph with a lightweight custom approach before selecting either.
- Deliver [requirements](REQUIREMENTS.md) in vertical slices. Check authorized feasibility first, use official handoffs when needed and reserve simulations for explicit test gaps. [Contracts](API_CONTRACTS.md) define boundaries.
- Enforce [security](SECURITY.md) and human control throughout. Use synthetic development data. No autonomous authorization, access bypass, invented results or unapproved external transactions.
- Compare fragmented navigation, deterministic orchestration, single-agent and multi-agent approaches under the [evaluation plan](EVALUATION.md). Keep experimental claims within the evidence.
- Follow [engineering rules](../AGENTS.md) and the [task graph](TASK_GRAPH.md). Use verified concurrent capacity for independent work with exclusive ownership and concise context. The coordinator owns shared contracts and acceptance. Record actual activity in the [agent log](AGENT_LOG.md).

## Milestone status

| Milestone | Owner decision and boundary |
| --- | --- |
| M0 | Complete. Owner approved research and architecture with the amendments incorporated above. |
| M1 | Done. Owner accepted the verified foundation on 9 December 2026. |
| M2 | Implemented and verified on 9 December 2026. Awaiting owner acceptance. The dated Bengaluru–Ooty workflow offers assisted handoffs and page-local reports. All direct provider operations remain unavailable. |
| M3–M10 | Planned. See [roadmap](ROADMAP.md) for dependencies and gates. |

M2 permits read-only feasibility checks, contracts and the first journey slice. No remote creation, commit, push, real transaction or government submission without explicit approval. Stop for M2 acceptance. Keep transient blockers in [handoff](HANDOFF.md).
