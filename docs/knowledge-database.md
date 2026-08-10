# Knowledge Database Operations

The local knowledge database combines external source snapshots, Qwen embeddings, Qdrant similarity search, Neo4j relations (optional), and Case-profile recommendations.

**Role boundary:** the database retrieves external reference material after recon. It does **not** decide attack paths, tool order, or severity. The model and Skills own decisions; Case evidence remains authoritative.

## Start persistent services

```powershell
$env:KNOWLEDGE_NEO4J_PASSWORD = "<local password>"
docker compose -f deploy/knowledge-compose.yml up -d
```

Services stay local:

```text
Qdrant: http://127.0.0.1:6333
Neo4j:  http://127.0.0.1:7474
```

## Synchronize external knowledge

```powershell
python scripts/knowledge_query.py --repo-root . sources status
python scripts/knowledge_query.py --repo-root . sources sync wafw00f-signatures --parse
python scripts/knowledge_query.py --repo-root . sources sync nuclei-templates --parse
python scripts/knowledge_query.py --repo-root . sources sync secknowledge --parse
```

Each source is pinned to its resolved commit under `data/knowledge/sources/<source>/<commit>/`.

## Create or resume embeddings

```powershell
$env:KNOWLEDGE_EMBEDDING_API_KEY = "<runtime key>"
python scripts/embed_external_source.py owasp-cheat-sheets --repo-root .
python scripts/embed_external_source.py payloads-all-the-things --repo-root .
python scripts/embed_external_source.py wafw00f-signatures --repo-root .
python scripts/embed_external_source.py secknowledge --repo-root .
```

The runner resumes from existing JSONL records and writes failures separately without discarding completed records.

## Import persistent indexes

```powershell
python scripts/import_qdrant.py --repo-root .
$env:KNOWLEDGE_NEO4J_PASSWORD = "<local password>"
python scripts/import_neo4j.py wafw00f-signatures --repo-root .
python scripts/import_neo4j.py nuclei-templates --repo-root .
```

## Query the database

```powershell
$env:KNOWLEDGE_EMBEDDING_API_KEY = "<runtime key>"
python scripts/knowledge_query.py --repo-root . query --operation semantic --query "SSRF URL fetch callback verification"
python scripts/knowledge_query.py --repo-root . --case <case-slug> query --operation recommend
```

`recommend` builds a profile from Case observations / `observations_add`, surface endpoints, interesting parameters, and structured signals. Free-text blockers are returned for the model but are **not** dumped into the semantic query. Output is external knowledge context and provenance; Skills and Hunter still own verification and evidence decisions.

## Post-recon usage (for agents)

After asset mapping / surface modeling on a case:

1. Ensure recon facts are in `cases/<slug>/state.json` (or workflow events):
   - `observations` / `observations_add` (`stack_*`, `vuln_*`, `waf_signal_*`, tech markers)
   - `surface.xhr_fetch.endpoints` + `surface.api_parameter_map` when available
2. Call MCP `knowledge_recommend(case_slug)` **or** hand-write `knowledge_search` with a tight technical query.
3. Read returned `profile.knowledge_query`, hit list (`title`, `source_path`, `snippet`, `metadata`), then let the model decide next probes.
4. Do not treat database hits as confirmed findings.

Manual search examples:

```text
knowledge_search("Laravel Ignition RCE CVE execute solution")
knowledge_search("Spring Boot Actuator heapdump exposure")
knowledge_search("Cloudflare WAF SQLi bypass")
knowledge_search("unauthenticated IDOR order id API")
```

## MCP tools

The project MCP configuration registers `knowledge_database` for both Claude and Codex project clients with:

```text
knowledge_health
knowledge_search
knowledge_recommend
```

Runtime embedding credentials are **not** stored in source, vectors, Case files, or database payloads.

Load them from a local file (preferred) or process environment:

```powershell
copy deploy\knowledge.env.example deploy\knowledge.env
# edit deploy\knowledge.env → set KNOWLEDGE_EMBEDDING_API_KEY=<SiliconFlow key>
```

`knowledge_mcp.py` and `SiliconFlowEmbeddingClient` auto-load `deploy/knowledge.env`
(or `$env:KNOWLEDGE_ENV_FILE`) on startup. Only `KNOWLEDGE_*` keys are read.
Existing process environment variables still win.

Approved embedding model is fixed to `Qwen/Qwen3-Embedding-8B` (4096-dim) so
query vectors match the local Qdrant collection `security_knowledge_qwen3_8b`.

```powershell
# After writing the key, restart the knowledge_database MCP, then:
# knowledge_health  → embedding_key_configured: true, qdrant_points > 0
# knowledge_search  → semantic hits with provenance + snippet
# knowledge_recommend(case) → profile terms from recon + related references
```

If `knowledge_search` raises `KNOWLEDGE_EMBEDDING_API_KEY is required`, the MCP
process was started without the env file — write `deploy/knowledge.env` and
restart the server.

## Verify

```powershell
python -m pytest tests/knowledge -q
python scripts/validate_knowledge_case.py qiuqiufaka-cn --repo-root .
python scripts/validate_knowledge_case.py 2026-08-09-fafaapi-ctf --repo-root .
```
