# Pi Host

Pi is the default interactive and model host for the OpenTgtyLab supervisor. It stays deliberately thin: the project extension appends the stable supervisor prompt and the current versioned bootstrap, while the Python control plane owns planning contracts, the Case blackboard, graph retrieval, worker dispatch, and recovery.

Run interactively from the repository root:

```bash
pi
```

Run under the control plane:

```bash
pi --mode rpc
```

Set `OPEN_TGTYLAB_BOOTSTRAP` to the generated bootstrap JSON path before launch. Pi discovers `.pi/extensions/open-tgtylab-supervisor.ts` and loads skills from `.agents/skills` and `.claude/skills` through `.pi/settings.json`.

Host boundary:

- Pi: model/provider selection, conversation UI, extension lifecycle, skill progressive disclosure, RPC transport.
- LangGraph-compatible supervisor: structured planning and round transitions.
- Temporal: durable worker execution and recovery when enabled.
- WorkflowStore: authoritative Case state.
- Qdrant/Neo4j: reference and attack-chain retrieval.
