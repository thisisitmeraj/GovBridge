# Execution evidence

All times are UTC. M0 and M1 ran on 2026-12-08. IDs are native runtime paths. Rows record worker-reported clock intervals, including time spent checking evidence. They do not measure CPU use. No simulated workers.

## M0

| Task | Worker | Start–end | Result |
|---|---|---|---|
| P1 | /root/probe1 | 05:13:05–05:13:20 | Clock probe passed |
| P2 | /root/probe2 | 05:13:12–05:13:24 | Clock probe passed |
| A | /root/probe1 | 05:13:45–05:14:15 | Five-provider sources checked |
| B | /root/probe2 | 05:13:52–05:14:02 | Stack documentation checked |
| C | /root/interop | 05:14:05–05:14:34 | Contracts and recovery sources checked |
| D | /root/probe2 | 05:14:23–05:14:29 | Security and evaluation references checked |

Probe overlap was eight seconds. All M0 work was read-only. The coordinator synthesized the findings in chat.

## M1

Independent tasks shared an empty workspace with exclusive file assignments. No base commit existed for worktrees. The coordinator owns shared interfaces and integration. No commit was authorized.

| Task | Worker | Start–end | Files and verification |
|---|---|---|---|
| A | /root/probe1 | 05:33:52–05:35:33 | Created PROJECT_CONTEXT, REQUIREMENTS, RESEARCH, INTEGRATIONS and ARCHITECTURE in docs. PowerShell checked headings, URLs and candidates. Reviewed sources. |
| B | /root/probe2 | 05:34:40–05:41:17 | Created .gitignore, .env.example, pyproject.toml, requirements.txt, local .venv, src/govbridge/{__init__,main}.py, tests/test_health.py and frontend/{index.html,package.json,package-lock.json,tsconfig.json,vite.config.ts,smoke.test.mjs,src/main.tsx,src/style.css}. Dependency installs succeeded after sandbox DNS failures and authorized retry. Targeted tests, routing, Ruff, clean npm install, type check and build passed. |
| C | /root/interop | 05:34:47–05:36:11 | Created AGENTS and docs/SECURITY, EVALUATION and TASK_GRAPH. PowerShell verified headings, 15 skill mappings and milestone coverage. |
| R | /root/probe1 | 05:38:29–05:38:44 | Reused for independent read-only review. Checked both briefs and 48 local links. No substantive gaps reported. |

All three intervals intersect from 05:34:47 through 05:35:33 (46 seconds). This demonstrates concurrent delegation only.

Coordinator /root initialized local main and owns README, docs/DECISIONS, API_CONTRACTS, ROADMAP, HANDOFF and this log. The sandbox denied Git metadata writes. Authorized desktop initialization succeeded. Desktop Git status works normally. Sandboxed reads used a command-scoped trust exception for this exact inspected workspace because Windows reports Administrators ownership. No global Git setting changed.

### Integrated verification

Coordinator updated PROJECT_CONTEXT after worker handoff. Reserved empty domain, adapter, test and evaluation directories locally. Git omits empty directories. The approved client lives in frontend/ instead of the superseded Python web directory.

| Check | Observed result |
|---|---|
| Python 3.13.5, SQLite 3.49.1 | Fresh local environment. All 24 pins satisfied, pip check clean. No second clean Python installation. |
| pytest -q, Ruff check and format | One backend test passed. Lint and formatting passed. |
| Node 22.13.0, npm 11.6.2 | Clean offline npm ci from lock succeeded. Dependency tree valid. Install reported zero npm audit findings. Strict TypeScript and production build passed. No separate JavaScript linter configured. |
| Uvicorn, Vite dev and preview | Direct and proxied health returned HTTP 200 with the expected JSON. Node smoke test passed against each frontend server. Isolated headless Chrome rendered connected in both modes and unavailable after stopping the backend. Both loopback ports refused connections after cleanup. |
| Documentation | Checked required files, five candidates, four experimental arms, deferred framework choice, owner gates and local links. |
| Git and security | No remote, commits, tracked or staged files. Reviewed candidate paths and scanned 30 proposed files for common credentials and private keys with no matches. Verified exclusions for local environments, secrets, databases, caches and builds. Pattern checks are limited. No provider calls or submissions. |
| Local resource snapshot | Logical bytes measured after verification were 72,510,228 for .venv, 61,698,492 for frontend/node_modules including cache and 225,137 for frontend/dist. No reliable token, cost or peak memory totals available. |

Startup and repeatable checks are in README. Owner accepted M1 on 2026-12-09.

## M2 • 2026-12-09

M1 acceptance released A, B and C. The coordinator fixed operation names and the return contract before dispatch. Research and review were read-only. C owned two files until handoff. No base commit existed for worktrees.

| Task | Native ID | Start–finish | Verification and files |
|---|---|---|---|
| A | /root/probe1 | 05:38:37–05:39:13 | Official bus portal and policy opens. Both assisted routes supported. No files. |
| B | /root/probe2 | 05:38:44–05:40:51 | Rail policy, requester spec and district evidence. Public GET checks. No files. |
| C | /root/interop | 05:38:51–05:39:52 | Created src/govbridge/capabilities.py and tests/contracts/test_capabilities.py. Targeted pytest failed before implementation, then 12 passed. Ruff passed. |
| P | /root/probe1 | 05:40:00–05:40:32 | Reused for six public HTTPS GET probes. Five HTML responses and one timeout. No files. |
| R | /root/probe1 | 05:41:02–05:41:26 | Independent source review and ASGI checks. Flagged browser destination validation. No files. |

Three-way overlap was 05:38:51–05:39:13 (22 seconds). Sandbox DNS failures were followed by authorized reads. See [operation evidence](INTEGRATIONS.md) for scope, timeouts and blocked permissions.

Coordinator /root extended C's policy and refund coverage after handoff. Changed src/govbridge/main.py, tests/test_journey.py, frontend/{index.html,vite.config.ts,smoke.test.mjs,src/main.tsx,src/style.css}, README, AGENTS and docs/{PROJECT_CONTEXT,HANDOFF,ARCHITECTURE,SECURITY,INTEGRATIONS,API_CONTRACTS,ROADMAP,AGENT_LOG}. No dependencies added.

- Journey tests initially returned 404. The added policy test initially returned UNAVAILABLE. After implementation, `python -m pytest -q` passed 25 cases including the health regression for the shared app. Resolved import order and test dictionary lint findings. `ruff check src tests` and `ruff format --check src tests` passed.
- `npm.cmd --prefix frontend run build` passed strict TypeScript and Vite. Default ports were occupied. Used temporary loopback API 18082 and preview 15174. `node --test frontend/smoke.test.mjs` passed both proxy tests with GOVBRIDGE_TEST_PORT set. Existing servers were untouched.
- Isolated headless Chrome at 375 px verified date validation, four assisted checks, report selection, reset, bus filtering, no horizontal overflow and failure handling. After R, the browser checks exact destinations and operations. An injected lookalike URL produced no link. No provider link was followed during this test. Temporary processes stopped.
- Reused M1 installation evidence. No authenticated calls, sandbox transactions, submissions, commits or pushes. No token or cost counters available.

## M6.9 - final verification

Three native workers were launched in the same coordinator turn with disjoint test ownership. The collaboration status showed all three active concurrently before any result returned. Worker interpreters lacked pytest, so the coordinator reran every focused test in the project virtual environment. Exact trustworthy wall-clock timestamps were not exposed by the current runtime, so none are invented here.

The coordinator corrected fixture registration and one test data-type assumption, then fixed the production recovery authorization gap in src/govbridge/persistence/recovery.py. The database context now tolerates an already-closed connection during cleanup, required by the restart regression.

| Check | Result |
|---|---|
| M6.9 focused suite | 9/9 passed |
| Pre-existing recovery subset | 45/45 passed |
| Ruff lint and formatting | Passed across 158 files |
| Full regression | 1327/1327 passed in 1540.05 seconds |
| Full regression warning | One existing Starlette/httpx deprecation warning |
| External effects | None |

M6.9.4g, 4h, 5, 6 and 7 are verified. M6.9.8 documentation is updated. Stop at the owner acceptance gate before M6.10.

## Narrow M6.9 acceptance audit

An already DISPATCHING attempt may be reconciled after later approval expiry or revocation. Historical grant and consumption validity is checked at claimed_at inside the atomic outcome transaction. The transaction also checks current workflow revision and owner. No adapter is called and no execution evidence is created. The shared RECONCILIATION_REQUIRED audit event and ADAPTER_OUTCOME_UNKNOWN code remain in use; a recovery-specific reason is deferred.

Focused recovery, restart, dispatch and executor tests: 23/23 passed. Ruff lint and format checks passed for the four touched Python files. The full regression was not repeated, as requested.

## M6.10 worker execution, 26 December 2026 UTC

Three native workers were launched before the coordinator integrated routes. The collaboration status showed all three running concurrently. Work had disjoint ownership.

| Worker | Ownership | Reported interval | Focused result |
|---|---|---|---|
| /root/m610_auth | workflow_auth.py, test_workflow_auth.py | 07:41:51–07:42:27 | 5 passed; Ruff passed |
| /root/m610_core | workflow_core_api.py, test_workflow_core_api.py | Exact interval not reported | 5 passed; Ruff passed |
| /root/m610_execution | workflow_execution_api.py, test_workflow_execution_api.py | Started about 07:40; completed 07:46:32 | 6 passed; Ruff passed |

The authentication worker was reused for independent read-only review from 07:44:27 to 07:45:03. It found no actor spoofing path and flagged missing successful execution coverage and an unbounded request body. End-to-end lifecycle coverage and a 256 KiB body limit were added. Coordinator-owned files are workflow_api_common.py, main.py, test_workflow_integration.py and canonical docs. Combined API tests passed 18/18. No external transactions occurred.

Final M6.10 regression: 1346/1346 passed in 626.53 seconds. Ruff lint and format checks passed on the new API files. One existing Starlette/httpx deprecation warning remains. No provider transaction was performed. Stop before M7 for owner acceptance.

## M7 development and verification - 30 December 2026

| Worker | Assignment |
|---|---|
| Policy7 | Recovery policy and reconciliation |
| Journey7 | Alternative journey generation |
| Revision7 | Durable workflow revisions |

The coordinator reported observing all three workers running concurrently.
Exact timing and token consumption are unavailable.

Codex integrated the recovery API before reaching its usage limit.
Independent review identified operator omission and completion snapshot risks.
Both fixes and their regression tests were present in the recovered implementation.

Manual continuation resolved remaining lint findings and completed verification.

- Focused tests: 60/60 passed.
- Full regression: 1406/1406 passed in 290.07 seconds.
- Ruff lint and formatting: 174 files passed.
- External transactions: none.
- Owner acceptance obtained on 30 December 2026.
