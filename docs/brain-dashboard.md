# baiqi-redteam-lab Brain Dashboard

`feat/multi-agent-attack-brain` now ships a local browser control plane for the **actually available** case/event system and supervised local workers.

## What is real today

- FastAPI dashboard API with durable Case creation, hash-chained event history, snapshots, timeline, SSE updates, operational topology, and case knowledge/evidence graph.
- A local process supervisor with native PID/exit-state truth and a built-in synthetic worker for verifying the whole UI loop.
- A React dashboard that shows master/worker topology, logs/timeline, capabilities, and graph relationships.
- Capability reporting for optional Hunter/workflow-host/JSReverser integrations. Unavailable dependencies are labelled unavailable/deferred; the UI does not pretend they are executing.

## CLI lifecycle

`scripts/brain.py` is the HTTP CLI for the same control plane; it is separate from the older local `scripts/orchestrator_cli.py`.

```powershell
python scripts/brain.py create https://target.example --name demo --objective "prove the bounded chain"
python scripts/brain.py start demo --adapter orchestrator --idempotency-key demo-start-001
python scripts/brain.py status demo --view runs
python scripts/brain.py events demo --cursor 0 --json
python scripts/brain.py cancel demo
python scripts/brain.py run https://target.example --name demo-run --adapter orchestrator --json
```

`run` performs create → start → poll until terminal. Use `BRAIN_BASE_URL` or global `--base-url` to select the API, and `BRAIN_TOKEN` or `--token` for bearer authentication. `--json` emits machine-readable output. `events --cursor N` resumes from the server event revision. Exit codes are `0` success, `1` failed/cancelled terminal run, `2` usage/API contract error, `3` timeout/connection interruption, and `4` server error.

Install the Python runtime:

```powershell
python -m pip install -r requirements-orchestrator.txt
```

Install the dashboard UI once:

```powershell
cd brain_frontend
npm install
npm run dev
```

In another PowerShell window, start the API:

```powershell
python scripts/brain.py doctor
python scripts/brain.py serve
```

Open `http://127.0.0.1:5173`.

1. Create a Case with a target URL and policy.
2. Select the Case and choose **Start synthetic run**.
3. Watch the master/worker graph and timeline update through SSE.
4. The worker is a local supervised fixture. It proves the control-plane state model before external worker adapters are configured.

The backend is localhost-only by default at `http://127.0.0.1:8765`. Set `BRAIN_ACCESS_TOKEN` before launching to require a local bearer token.

## CLI

```powershell
python scripts/brain.py doctor
python scripts/brain.py create-case https://target.example --name target-example
python scripts/brain.py serve --port 8765
```

## Truth model

| Label | Meaning |
|---|---|
| `native_runtime` | The local supervisor owns the process and has current process information. |
| `event_derived` | State reconstructed from the case event log. It is history, not an alive-process claim. |
| `stale` | The recorded heartbeat is no longer fresh. |
| `external_unavailable` | A required external host/adapter is not configured. |
| `unknown` | No trustworthy status source is available. |

## Next adapters

The dashboard intentionally separates its runtime adapter seam from Hunter and MCP. Add explicit host adapters for Claude workflow execution, Hunter MCP, JSReverser timelines, and later Pi/Temporal/LangGraph without allowing recursive MCP dispatch.
