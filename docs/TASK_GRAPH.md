# Dependency and ownership map

Use [roadmap](ROADMAP.md) for milestone gates and [contracts](API_CONTRACTS.md) for shared interfaces. Rows describe readiness, subject to owner authorization. Actual dispatch and results belong in [activity history](AGENT_LOG.md).

| Task | Needs | Output and ownership |
| --- | --- | --- |
| M1-A | Approved M0 amendments | Documentation worker owns context, requirements, research, integrations and architecture. |
| M1-B | Same | Foundation worker owns runtime, tests, dependencies, environment template and exclusions. |
| M1-C | Same | Governance worker owns AGENTS, security, evaluation and this graph. |
| M1 integration | A, B, C | Coordinator owns README, decisions, shared contracts, roadmap, log and handoff. Check [M1 gates](../AGENTS.md). |
| M2 evidence | M1 acceptance | Independently verify access and authorized operations for each of five candidates. Record blockers and supported modes. |
| M2 contract | Initial evidence | Coordinator freezes a minimal operation contract and test cases for one feasible slice. Continue remaining probes concurrently. |
| M3 adapters and M4 registry | Stable operation contract | Work per provider as evidence arrives. Registry discovery can proceed alongside the first adapter. Prove one goal through discovery, validated input and an honestly labelled result before expanding. |
| M5 planning | Capability schema and example slice | Compare deterministic and AI plans. Keep executor independent of planner selection. |
| M6 execution | Action, state and consent contracts | Develop persistence and approvals alongside planning. Gate consequential execution on authorization and recovery checks. |
| M7 recovery | Durable transition contract | Prepare faults early. Verify restart, reconciliation and duplicate prevention against M6. |
| M8 interface | Slice and event contracts | Start read-only citizen flow early. Add approvals and actual activity history as execution events become available. |
| M9 assurance | Fixtures throughout, integrated M3-M8 for final runs | Apply security checks continuously. Run paired evaluations on the integrated slice. |
| M10 release | Reviewed M9 evidence | Reproduce setup and research results, document limitations and obtain required release authorization. |

For later dispatch split ownership by concrete file before work starts. Serialize shared schema edits through the coordinator. Recheck affected consumers after contract changes. A blocked provider need not stall unrelated work.
