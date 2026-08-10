# Orchestrator Runtime

## Install

```powershell
python -m pip install -r requirements-orchestrator.txt
npm install -g @earendil-works/pi-coding-agent@0.84.1
python scripts/build_attack_graph.py --repo-root .
```

Pi is the default master-agent host. Run from the repository root so it discovers `.pi/extensions/open-tgtylab-supervisor.ts` and `.pi/settings.json`:

```powershell
python scripts/orchestrator_cli.py bootstrap cases/<case> --output .opentgtylab/bootstrap.json
$env:OPEN_TGTYLAB_BOOTSTRAP = (Resolve-Path .opentgtylab/bootstrap.json)
pi
```

Copy `config/orchestrator-workers.example.json` to a local worker registry and replace each command with a CLI that accepts one `WorkerTask` JSON object on stdin and emits progress plus one terminal `WorkerResult` over JSONL.

Run locally:

```powershell
python scripts/orchestrator_cli.py run cases/<case> --workers config/orchestrator-workers.json --capability web.recon.surface
```

Run durably with Temporal:

```powershell
docker compose -f deploy/temporal-compose.yml up -d
python scripts/temporal_worker.py --workers config/orchestrator-workers.json
```

The Case `workflow.events.jsonl` is authoritative. Pi sessions, LangGraph state, and Temporal history can all be discarded and rebuilt from it.
