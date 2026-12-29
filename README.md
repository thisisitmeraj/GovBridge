# GovBridge

A local-first citizen service orchestration research project for SIH260129. The first journey covers Bengaluru to Ooty. Select a departure date and bus, rail or both. Review the official links and record what you found in each dropdown. Reports are unverified and last only until a new search, input change or page reload.

The local planner sends no journey data to providers. Opening a link visits the official site manually. Schedules, inventory, fares and permit applicability remain unknown. No booking, simulation or model call occurs.

Read the [approved baseline](docs/PROJECT_CONTEXT.md), [handoff](docs/HANDOFF.md) and [engineering rules](AGENTS.md). The [roadmap](docs/ROADMAP.md) separates planned behavior from this slice.

## Set up on Windows

Run PowerShell from the repository root with Python 3.13 and Node 22.13 or later in the 22.x line, including npm. Initial installation needs registry access. No global packages, activation or secrets are required.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
```

Defaults work without an environment file. For a different API port, copy `.env.example` to `.env` at the root, change `GOVBRIDGE_API_PORT`, match Uvicorn's port below and restart both processes. Keep secrets out of the client and Git.

## Start locally

In one terminal run

```powershell
.\.venv\Scripts\python.exe -m uvicorn govbridge.main:app --app-dir src --host 127.0.0.1 --port 8000
```

In a second terminal run

```powershell
npm.cmd --prefix frontend run dev
```

Open [the client](http://127.0.0.1:5173/). Compare [direct health](http://127.0.0.1:8000/health) with [proxied health](http://127.0.0.1:5173/health). Both should return `{"status":"ok"}`. If the check fails, verify the backend port and reload. Stop each process with Ctrl+C. Keep development servers on loopback.

## Verify

### Local durable workflow API

Set a random server-only token before starting Uvicorn, for example with Python's secrets.token_urlsafe(32). Set GOVBRIDGE_LOCAL_TOKEN to that value and optionally GOVBRIDGE_DB_PATH to an absolute local SQLite path. Send the token as an Authorization Bearer header to /api/workflows. The server assigns the actor local-owner; client owner fields are rejected. Keep the token out of the frontend and source control. This is a single-user development interface.

With both development servers running, run `npm.cmd --prefix frontend test` in a third terminal. It checks the page, health and assisted journey through the proxy. Stop the development client before starting preview on the same port. If using a different frontend port with `-- --port 15174`, set `$env:GOVBRIDGE_TEST_PORT='15174'` in the test terminal.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
npm.cmd --prefix frontend ls --depth=0
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run preview
```

Build runs TypeScript checking before Vite bundles the client. Preview serves the built files locally. Keep the backend running for the connectivity check. See [verification procedures](AGENTS.md) and [execution evidence](docs/AGENT_LOG.md).
