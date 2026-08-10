# OpenTgtyLab Multi-Agent Attack Brain

OpenTgtyLab now includes an event-sourced multi-agent orchestration layer and an AI-readable hybrid attack graph. The system is designed for repeatable CTF and lab workflows: one master agent plans and replans, independent CLI workers execute capability-scoped tasks, and every accepted observation and proof is linked to an immutable Case event log.

## Architecture

```text
Pi master-agent host
        │
        ▼
LangGraph supervisor
plan → fan-out → ingest → retrieve → replan/proof
        │
        ├── WorkflowStore: authoritative Case state and hash-chained events
        ├── Skills registry: capability routing and worker operating standards
        ├── Temporal: durable CLI execution, retries, heartbeats, recovery
        └── Hybrid knowledge layer
              ├── Qdrant: semantic retrieval
              └── Attack graph / Neo4j: bounded multi-hop chains
```

### Responsibility boundaries

- **Pi** is the default interactive host. It provides a minimal terminal agent, model/provider selection, extensions, native Agent Skills, JSON/RPC modes, and an embeddable SDK.
- **LangGraph** owns the bounded supervisor decision loop for one Case.
- **Temporal** owns durable process execution. It does not replace Case state.
- **WorkflowStore** remains the only authoritative source for scope, plans, tasks, observations, evidence, retrieval, and proof state.
- **Qdrant** retrieves semantically related external knowledge.
- **The attack graph** represents typed relationships such as `REQUIRES`, `ENABLES`, `PIVOTS_TO`, `BLOCKED_BY`, `VALIDATED_BY`, and `SATISFIES`.
- **Workers** consume one versioned `WorkerTask` and emit JSONL progress plus exactly one terminal `WorkerResult`.

## Requirements

### Required

- Python 3.11 or newer
- Node.js 22.19 or newer
- Docker Desktop or a compatible Docker Engine
- Pi coding agent
- LangGraph
- Temporal Python SDK
- Qdrant and Neo4j containers for the persistent knowledge services

Install the orchestration dependencies:

```powershell
python -m pip install -r requirements-orchestrator.txt
npm install -g @earendil-works/pi-coding-agent@0.84.1
```

### Kali

Kali is used as an execution backend, not as the master-agent framework. The project includes a Kali Docker MCP adapter under:

```text
tools/skills/mcp/KaliDockerMCP/
```

The adapter runs approved tools inside a local `kali-tools` container. The local `.venv` is intentionally excluded from Git; recreate it from `pyproject.toml`/`uv.lock`.

Typical local services:

```text
kali-tools              security CLI execution
opentgtylab-qdrant      semantic vector search
opentgtylab-neo4j       attack graph storage
opentgtylab-temporal    durable workflow runtime
```

## Brain CLI lifecycle

The Brain CLI is the HTTP client for the FastAPI control plane. It is separate from the older local `scripts/orchestrator_cli.py`.

```powershell
python scripts/brain.py serve
python scripts/brain.py create https://target.example --name demo --objective "prove the bounded chain"
python scripts/brain.py start demo --adapter orchestrator --idempotency-key demo-start-001
python scripts/brain.py status demo
python scripts/brain.py status demo --view runs
python scripts/brain.py events demo --cursor 0 --json
python scripts/brain.py cancel demo
python scripts/brain.py run https://target.example --name demo-run --adapter orchestrator --json
```

Set `BRAIN_BASE_URL` to override the default `http://127.0.0.1:8765/api/v1`, and `BRAIN_TOKEN` for a local bearer token. Use global `--json` for machine-readable output. `run` performs create → start → poll until a terminal state; `--max-wait` controls the wait budget. Exit code `0` means success, `1` a failed/cancelled terminal run, `2` CLI/API contract errors, `3` timeout or connection interruption, and `4` server errors.

`events` reads the SSE event stream once by default. Pass `--cursor N` to resume from a revision. The CLI preserves the server event IDs and does not treat local output as Case state.


### Fastest path: browser control plane

For the shipped local dashboard and a verifiable end-to-end runtime loop, start with the Brain control plane rather than Pi/Temporal:

```powershell
python -m pip install -r requirements-orchestrator.txt
python scripts/brain.py doctor
python scripts/brain.py serve
```

In a second terminal:

```powershell
cd brain_frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`, create a Case, and select **Start synthetic run**. The synthetic worker is a local supervised fixture: its PID, log output, completion state and event timeline are all visible live. Optional Hunter, workflow-host and JSReverser capabilities appear as ready/deferred/unavailable based on the actual machine configuration. See [`docs/brain-dashboard.md`](docs/brain-dashboard.md).

### 1. Start the knowledge services

Create the local environment file from the example and keep it untracked:

```powershell
Copy-Item deploy/knowledge.env.example deploy/knowledge.env
```

Start Qdrant and Neo4j:

```powershell
docker compose -f deploy/knowledge-compose.yml up -d
```

Build the compact attack graph from canonical Skill Manifests:

```powershell
python scripts/build_attack_graph.py --repo-root .
```

### 2. Start Temporal

```powershell
docker compose -f deploy/temporal-compose.yml up -d
```

Copy the worker registry example and replace the placeholder commands with local CLI worker entrypoints:

```powershell
Copy-Item config/orchestrator-workers.example.json config/orchestrator-workers.json
```

The local worker registry may contain machine-specific executable paths and is not intended for public commits.

Start the Temporal worker:

```powershell
python scripts/temporal_worker.py --workers config/orchestrator-workers.json
```

### 3. Create or open a Case

Cases live under `cases/` and are intentionally ignored by Git.

Generate a versioned session bootstrap:

```powershell
python scripts/orchestrator_cli.py bootstrap cases/<case> `
  --output .opentgtylab/bootstrap.json
```

Start Pi from the repository root:

```powershell
$env:OPEN_TGTYLAB_BOOTSTRAP = (Resolve-Path .opentgtylab/bootstrap.json)
pi
```

Pi loads:

- `.pi/extensions/open-tgtylab-supervisor.ts`
- `.pi/settings.json`
- generated skills from `.agents/skills/`
- the stable supervisor prompt from `prompts/`
- the volatile Case bootstrap from `OPEN_TGTYLAB_BOOTSTRAP`

### 4. Run a bounded local supervisor loop

```powershell
python scripts/orchestrator_cli.py run cases/<case> `
  --workers config/orchestrator-workers.json `
  --capability web.recon.surface `
  --max-rounds 4
```

Inspect the durable state:

```powershell
python scripts/orchestrator_cli.py status cases/<case>
```

## Skills

Canonical skill definitions live in `skills-src/`. Each manifest declares:

- capability IDs and dependencies
- required inputs and preconditions
- allowed tool bindings per CLI
- ordered operating procedure and completion criteria
- evidence and redaction requirements
- stop conditions
- attack-graph inputs, outputs, and relationship vocabulary
- compatible worker hosts

The initial vertical slice contains:

```text
web.recon                → web.recon.surface
web.sqli-validation      → web.sqli.validate
evidence.verifier        → evidence.verify
```

Generated Agent Skills under `.agents/skills/` include the canonical manifest digest. Worker results must echo the expected Skill digest, Case revision, Case state hash, scope hash, and task key.

## Knowledge layer

The MCP server exposes:

```text
knowledge_health
knowledge_search
knowledge_recommend
knowledge_chain_search
knowledge_graph_neighborhood
```

`knowledge_search` remains Qdrant semantic retrieval. `knowledge_chain_search` traverses typed attack relations and returns compact chain cards with:

- node and edge paths
- confidence and evidence references
- missing prerequisites
- blockers and mitigations
- the next verification capability

Database output is reference context. Case observations and evidence determine whether a proposed edge becomes validated, blocked, or rejected.

## Privacy and repository hygiene

The following remain local and are ignored:

```text
cases/                    target state and evidence
sessions/                 responses, SQLite state, screenshots, cookies
exports/ notes/ reports/  work products
settings.local.json       local harness settings
deploy/knowledge.env      embedding and database credentials
.opentgtylab/              generated session bootstraps
.claude/worktrees/         temporary agent worktrees
data/knowledge/**          downloaded corpora, vectors, caches
tools/**/.venv/            local Python environments
```

The only committed file under `data/knowledge/` is the deterministic, credential-free `attack-graph-v1.json`.

Never commit API keys, passwords, session cookies, authorization headers, tokens, Case evidence, browser captures, database files, or target-specific response bodies.

## Validation

Run the full suite:

```powershell
python -m pytest tests -q
```

Current verified baseline:

```text
130 passed
Pi RPC handshake passed
Temporal ephemeral workflow passed
Production CLI two-round proof flow passed
All JSON Schemas valid
Persistent attack graph valid with bounded multi-hop paths
```

Additional operations documentation:

- `docs/orchestrator-runtime.md`
- `docs/pi-supervisor-host.md`
- `docs/knowledge-database.md`
