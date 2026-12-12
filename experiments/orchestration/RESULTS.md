
# GovBridge Orchestration Framework Evaluation

Date: 11 December 2026

## Objective

Compare lightweight Python orchestration and LangGraph
for local-first agentic government service coordination.

## Experimental environment

- Intel Core i5-8250U
- 8 GB RAM
- Windows
- Python 3.13.5
- LangGraph 1.3.2
- psutil 7.2.2
- SQLite 3.49.1
- LangGraph SQLite checkpoint 3.2.0

## Performance results

| Metric | Custom | LangGraph |
|---|---:|---:|
| Initial rounds | 20 | 20 |
| Repeated rounds | 50 | 50 |
| Initial setup ms | 0.00 | 19920.26 |
| Repeated setup ms | 0.00 | 3433.93 |
| Initial median ms | 203.38 | 211.70 |
| Repeated median ms | 203.03 | 207.26 |
| Final RSS MiB | 21.19 | 72.96 |
| Minimum overlap ms | 197.85 | 195.69 |

Both engines demonstrated concurrent worker execution.

## Correctness results

Both engines passed:

- Dependency ordering
- Approval enforcement
- Approved execution
- Worker failure isolation
- Dependent action blocking
- Persistent approval pause
- Unauthorized restart blocking
- Approved restart recovery
- Local duplicate effect prevention

Shared contracts also passed permission denial,
missing dependency rejection and cycle rejection.

## Recommendation

Adopt lightweight custom Python orchestration.

Use deterministic dependency graphs, bounded concurrency
and application-controlled SQLite persistence.

Keep planning, validation and execution independent.
Allow future orchestration framework replacement.

## Limitations

- Workloads use synthetic I/O tasks, not LLM agents.
- Memory measurements represent final RSS, not peak RAM.
- Setup includes framework imports and varies between runs.
- Custom persistence stores approvals and effect records,
  not a complete durable dependency graph.
- LangGraph uses native SQLite graph checkpointing.
- Duplicate prevention uses local database uniqueness.
- External transaction recovery remains untested.
- Implementation effort was not quantitatively measured.
- No real government service calls were performed.

The recommendation applies to the current MVP scope,
not all possible agentic AI workloads.
