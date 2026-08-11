# EXTERNAL / GLUE — Do not rewrite

These components stay as-is. The Go control plane talks to them only through seams in `SEAMS.md`.

## UI

- `brain_frontend/` — PentAGI-based workbench. Consumes REST+SSE only.

## Tool hosts / MCP

- Kali Docker tools MCP and catalog
- Hunter tools gateway
- Burp MCP
- Chrome / browser MCP
- Any future MCP under `tools/skills/mcp/`

## Knowledge & graph

- `src/opentgtylab_knowledge/` (or equivalent package)
- Qdrant, Neo4j, embeddings
- Attack graph store loaders used by retrieval today

Go calls knowledge via seam (HTTP/subprocess JSON). It does not reimplement vector search or graph DB access.

## Planner / executor hosts

- Pi coding agent / Node host
- Grok or other executor providers
- Prompt files under `prompts/brain/`

## In-tree Python adapters (remain worker-side)

- `src/opentgtylab_orchestrator/adapters/`
- `src/opentgtylab_orchestrator/hosts/`
- `src/opentgtylab_orchestrator/prompting/`
- `src/opentgtylab_orchestrator/subprocess_adapter.py` (may be invoked as worker process)

## Infra

- Docker compose services (kali-tools, qdrant, neo4j, temporal)
- Temporal server itself (optional durable wrapper may call it later; not required for first cutover)

## Client scripts

- `scripts/brain.py` — keep as thin HTTP client; do not rewrite into Go unless needed later
- Other thin tool wrappers

## Rule

If a change would require editing EXTERNAL code to make `braind` work, stop and fix the seam instead.
