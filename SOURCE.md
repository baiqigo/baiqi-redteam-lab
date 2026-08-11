# Source and Attribution

## This distribution (Baiqi)

| Repo | Role | URL |
|---|---|---|
| **baiqi-redteam-lab** | Full security research lab (this tree) — workbench, Hunter integration, Brain control plane, dashboard | https://github.com/baiqigo/baiqi-redteam-lab |
| **baiqi-attack-graph-rag** | Multi-agent attack-graph / RAG core (Pi · LangGraph · Temporal worker package) | https://github.com/baiqigo/baiqi-attack-graph-rag |

Local git remotes for this checkout:

```text
origin        → baiqigo/baiqi-redteam-lab          (lab, default push/pull)
attack-graph  → baiqigo/baiqi-attack-graph-rag     (multi-agent core)
```

Do **not** treat upstream OpenTgtyLab as the day-to-day remote. Commits go to Baiqi repos.

## Primary upstream projects (attribution only)

- OpenTgtyLab: https://github.com/GeniusHu-tgty/Open-tgtylab
- Hunter: https://github.com/GeniusHu-tgty/Hunter

`baiqi-redteam-lab` is a Baiqi-maintained distribution descended from the OpenTgtyLab security research workbench, extended with the Pi/LangGraph/Temporal multi-agent supervisor and hybrid attack-graph knowledge layer. Upstream names appear here for license/history only — product identity and clone URLs are Baiqi.

## Additional frameworks used through package or service dependencies

- Pi coding agent: https://github.com/earendil-works/pi — MIT
- LangGraph: https://github.com/langchain-ai/langgraph — MIT
- Temporal: https://github.com/temporalio/temporal — MIT
- Qdrant: https://github.com/qdrant/qdrant — Apache-2.0
- Neo4j: https://github.com/neo4j/neo4j — Neo4j Community Edition terms
- Neo4j GraphRAG Python: https://github.com/neo4j/neo4j-graphrag-python — Apache-2.0

Those projects are not relicensed by this repository. Their own licenses apply to their packages, binaries, images, and services.

## Distribution license

This repository retains the upstream GPL-3.0 license. Source files that carry a different explicit license notice remain governed by that notice.

## Privacy boundary

The published repository intentionally excludes local credentials, Case evidence, session databases, target responses, screenshots, downloaded knowledge corpora, vectors, virtual environments, and machine-specific worker configurations. See `.gitignore` and `README.orchestrator.md` for the complete runtime boundary.
