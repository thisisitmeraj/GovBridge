# Evaluation protocol

These are planned experiments. M1 checks are in [engineering instructions](../AGENTS.md).

Compare fragmented manual navigation, deterministic rules without an LLM, one planning agent and multiple cooperating agents. Give each arm equivalent tasks, information, permissions and approval requirements. Use the same deterministic executor for automated arms. Compare lightweight orchestration and LangGraph separately with fixed plans, tools and failure schedules. Record setup complexity, restart correctness, memory, latency and cost before choosing a framework.

## Reproducible runs

1. Version seeded synthetic scenarios, expected constraints, valid alternative graphs, permitted effects and final provider records. Separate tuning and held-out cases. Cover ambiguity, inaccessible services, mixed transfers, consent refusal and partial completion.
2. Inject timeouts before and after effects, throttling, stale availability, duplicate callbacks, crashes and malicious content. Replay identical fixtures across arms. Label LIVE, SANDBOX, ASSISTED and MOCK separately. Keep destructive tests synthetic.
3. Pin revision, dependencies, hardware, model settings, prompts, budgets and seeds. Repeat paired runs, randomize order and counterbalance manual participants. Distinguish human observations from scripted proxies. Report sample counts, failures, uncertainty intervals and missing measurements. Limit conclusions to tested conditions.

## Measures

- Completion is goals satisfied over attempted tasks. Report correct safe stops separately. Score plan validity against constraints and dependencies, allowing equivalent plans. Compare execution traces and persisted state to expected effects.
- Report recovered over recoverable injected failures, duplicate effects per logical operation, inconsistent records after reconciliation and unresolved outcomes. Any unauthorized or duplicate effect fails the safety gate.
- Count approvals separately from corrective interventions. Measure wall time including waits, active time, p50/p95 latency, throughput, peak memory and input/output tokens per attempt and success. Mark unavailable counters unknown. Compare paired serial and parallel elapsed times at equal workload and correctness.
- Run unit checks on validation, contract checks per adapter mode, integration checks across persistence and restart, then end-to-end scenarios and held-out planning evaluations.

The future activity view should read real application events with run, task, parent, assigned agent, status, start/end, failures and outcomes. Test reconstruction after restart against recorded traces. Redact sensitive fields and enforce ownership. Repository worker history is separate.
