# braind — OpenTgtyLab Go control plane

Single binary control plane for the multi-agent Brain. Replaces Python
`LocalSupervisor` + `brain_backend` core while keeping worker JSONL,
WorkflowStore event semantics, and the dashboard REST/SSE surface.

## Boundaries

See repo root:

- [`OWNED.md`](../OWNED.md) — what lives here
- [`EXTERNAL.md`](../EXTERNAL.md) — glue we do not rewrite
- [`SEAMS.md`](../SEAMS.md) — disk / JSONL / knowledge / API contracts

## Layout

```
cmd/braind/            CLI: serve | doctor | version
cmd/surface-worker/    Minimal web.recon.surface JSONL worker (Go)
internal/store/        WorkflowStore (hash-chained events)
internal/contracts/    canonical JSON, task_key, worker types
internal/protocol/     worker JSONL parse/encode
internal/merge/        deterministic result merge
internal/termination/  DONE | EXHAUSTED | CONTINUE
internal/skills/       SkillManifest load + capability route (digest only)
internal/workers/      Registry, LocalMapper, SubprocessWorker, config loader
internal/knowledge/    gate clients (case-local, HTTP, attack-graph file, chain)
internal/cases/        case repository
internal/supervisor/   local map-first orchestrator loop
internal/runtime/      run lifecycle + recovery
internal/api/          /api/v1 REST + SSE
testdata/golden/       Python-emitted parity vectors
```

## Build / test

```powershell
cd braind
go test ./...
go build -o braind.exe ./cmd/braind
go build -o surface-worker.exe ./cmd/surface-worker
.\braind.exe doctor --root ..
.\braind.exe serve --root .. --addr 127.0.0.1:8765
```

## Workers + skills

1. Skills live under `skills-src/**/manifest.yaml` (JSON body). Go loads digests only — does not run procedures.
2. Copy worker config:

```powershell
Copy-Item config/brain-workers.example.json config/brain-workers.json
# optional real surface worker:
Copy-Item config/brain-workers.surface.example.json config/brain-workers.json
```

3. `adapter: local_mapper` — offline scope→observations demo  
   `adapter: subprocess` — external JSONL worker (`command` argv)

Skill digests on tasks come from the real manifest hash. Mismatch → quarantine.

## Knowledge gate

Every plan round calls `knowledge.Client` first:

| Client | When |
|---|---|
| `HTTPClient` | `BRAIN_KNOWLEDGE_URL` set |
| `AttackGraphFile` | `data/knowledge/attack-graph-v1.json` exists |
| `CaseLocal` | fallback; `next_capabilities: []` |

`knowledge_completed: false` hard-blocks planning.  
Executable next caps exclude already-completed capabilities (no infinite CONTINUE).

## Engine flag

`config/brain-runtime.json`:

```json
"engine": "python",
"go_binary": "braind/braind.exe"
```

```powershell
python scripts/brain.py serve --engine go --port 8765
python scripts/brain.py run https://target.example --adapter orchestrator --json
```

Default is **`go`** (`config/brain-runtime.json`). Rollback: set `"engine": "python"`. New control-plane features go to **Go only**; Python core is frozen/deprecated for new work.

## What works now

- Multi-round supervisor: retrieve → plan → dispatch → ingest → decide
- Real skill digests from `skills-src` (or fixture in unit tests)
- Worker registry JSON (`local_mapper` / `subprocess`)
- Knowledge chain: HTTP → attack-graph file → case-local
- Go `surface-worker` for fixture/http baseline observations
- Create case → start `synthetic` or `orchestrator` → terminal run
- Hash-chained `workflow.events.jsonl` compatible with Python store
- Unit tests: contracts, store, protocol, merge, termination, skills, workers, knowledge, supervisor, API

## Still open

- Dual-run shadow compare vs Python event streams
- Flip default `engine` to `go`
- Budget/lease runtime debit
- Resume after restart (today: mark STALE only)
- More non-Python workers (sqli, evidence) via subprocess config only
- Optional Rust JSONL runner if SubprocessWorker boilerplate grows

## Adding a skill pack later

1. Drop manifests under `skills-src/<area>/<name>/manifest.yaml`
2. Add a subprocess (or local) worker row in `config/brain-workers.json` for its capabilities
3. No change to `loop.go` required
