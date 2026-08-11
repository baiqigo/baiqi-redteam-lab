# SEAMS — OWNED ↔ EXTERNAL contracts

Stable boundaries. Changing a seam requires dual-run proof and a plan update.

## 1. WorkflowStore (disk)

**Path:** `cases/<slug>/workflow.events.jsonl` (+ `workflow.json` cache, `.workflow.lock`)

**Rules:**

- Append-only JSONL events
- `event_hash = sha256(canonical_json(event without event_hash))`
- `canonical_json`: `json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",", ":"))`
- Revisions start at 1; `previous_event_hash` chains
- First event must be `workflow.created`
- Materialization must match Python `materialize_events` for all known event types used by brain

**Owners:** Go `internal/store` after cutover; Python until dual-run green.

## 2. Worker JSONL

**Direction:** supervisor → worker stdin one task object; worker → stdout progress lines then exactly one `worker.result`.

**Message types:** `worker.task` (in), `worker.progress`, `worker.result`.

**Hashing:**

- `task_key = sha256_value({workflow_id, round, capability, input, scope_snapshot_hash})`
- `result_hash = sha256_value(result.to_dict())`

**Go role:** encode task, spawn process, parse JSONL, validate anchors via `validate_against`.

**Not Go role:** implement Kali/Hunter/Burp/Chrome catalogs.

## 3. Knowledge gate

**When:** every supervisor round, before plan.

**Required result fields:**

```json
{
  "knowledge_completed": true,
  "knowledge_source": "attack_graph|mcp|case-local|...",
  "knowledge_hash": "<sha256>",
  "next_capabilities": ["..."],
  "advisory": true
}
```

- `knowledge_completed: false` or non-object → plan blocked (hard error)
- Persist via `retrieval.completed` event
- Implementation may call EXTERNAL knowledge service; unit tests use a mock client

**Config:** `config/brain-runtime.json` → `knowledge.required_before_plan`

## 4. Skill digests

- Go reads skill manifest digests for task `required_skills`
- Does not execute skill code
- Digest mismatch on result → quarantine

## 5. Dashboard HTTP/SSE

Base: `/api/v1`

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | `{status, repo_root, api_version}` |
| GET | `/capabilities` | native + adapter status |
| GET/POST | `/cases` | list / create |
| GET | `/cases/{id}` | snapshot + revision |
| GET | `/cases/{id}/timeline` | events after revision |
| GET | `/cases/{id}/events` | SSE; honor `Last-Event-ID` |
| POST | `/cases/{id}/commands/start` | idempotency_key required |
| POST | `/cases/{id}/commands/cancel` | |
| GET | `/cases/{id}/runs` | |
| GET | `/cases/{id}/knowledge-graph` | projection |
| GET | `/cases/{id}/operational-graph` | projection |

Auth: optional `BRAIN_ACCESS_TOKEN` Bearer (same as Python).

## 6. Runtime engine flag

`config/brain-runtime.json`:

```json
{
  "engine": "python"
}
```

Values: `go` (default) | `python` (rollback only).

Launchers / doctor scripts choose binary or uvicorn based on this flag. Rollback = flip flag to `python`.

## 7. Synthetic / demo worker

Python `brain_backend.app.runtime.synthetic_worker` remains an EXTERNAL process that Go may spawn for `adapter=synthetic`, preserving dashboard demo path without porting demo logic into Go business core.
