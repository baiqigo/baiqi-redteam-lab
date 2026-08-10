# Source and Attribution

`baiqi-redteam-lab` is a maintained distribution of the OpenTgtyLab security research workbench.

## Primary upstream projects

- OpenTgtyLab: https://github.com/GeniusHu-tgty/Open-tgtylab
- Hunter: https://github.com/GeniusHu-tgty/Hunter

The snapshot was prepared from the local OpenTgtyLab integration branch after adding the Pi/LangGraph/Temporal multi-agent supervisor and hybrid attack-graph knowledge layer.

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
