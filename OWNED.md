# OWNED — Control plane rewritten into Go (`braind`)

Anything listed here is the multi-agent Brain **control plane**. Target language: Go. Package root: `braind/`.

## In scope

| Area | Current home | Go home |
|---|---|---|
| Workflow event store + materialize | `scripts/misc/workflow_state.py` | `braind/internal/store` |
| Wire contracts / hashing | `src/opentgtylab_orchestrator/contracts.py` | `braind/internal/contracts` |
| Worker JSONL protocol | `.../worker_protocol.py` | `braind/internal/protocol` |
| Merge | `.../merge.py` | `braind/internal/merge` |
| Termination | `.../termination.py` | `braind/internal/termination` |
| Blackboard | `.../blackboard.py` | `braind/internal/blackboard` |
| Supervisor loop | `.../supervisor.py` (drop LangGraph) | `braind/internal/supervisor` |
| Case repo + runs | `brain_backend/app/domain/*` | `braind/internal/cases` |
| HTTP + SSE API | `brain_backend/app/main.py` | `braind/internal/api` |
| Runtime supervisor lifecycle | `brain_backend/app/runtime/supervisor.py` | `braind/internal/runtime` |
| Schemas (freeze, not redesign) | `schemas/*.schema.json` | validated by Go; source of truth stays JSON Schema |
| Binary / CLI | — | `braind/cmd/braind` |
| Skill digest route | `src/opentgtylab_skills` (read-only parity) | `braind/internal/skills` |
| Worker registry config | `config/orchestrator-workers*.json` | `config/brain-workers.json` + `internal/workers` |
| Surface JSONL worker (demo) | — | `braind/cmd/surface-worker` |

## Ownership rules

1. **Event semantics are law.** `event_hash`, revision chain, and materialization must match Python goldens.
2. **Worker protocol is law.** External workers must not need changes.
3. **No adapter logic.** Spawning and validating worker I/O is owned; tool catalogs are not.
4. **Knowledge is a client.** Go owns the gate (must call before plan); knowledge backends stay EXTERNAL.
5. **API compatibility.** Dashboard and `scripts/brain.py` keep working against the same routes.

## Explicitly not owned (even if currently under orchestrator/)

- `adapters/*` (kali, hunter, burp, chrome, network, asset_providers)
- `hosts/pi.py` and `prompting/*`
- `opentgtylab_knowledge/*`
- `brain_frontend/*`
- MCP servers under `tools/skills/mcp/`

See `EXTERNAL.md` and `SEAMS.md`.

## Deprecation

Python brain_backend + opentgtylab_orchestrator supervisor core are **frozen**.
Default engine is Go (braind). Do not add features to the Python control plane;
port or extend braind instead. Thin clients (scripts/brain.py) and EXTERNAL adapters may remain.
