# Supervisor Workflow

1. **INIT** — validate bootstrap, revision, scope, objective, policy, worker registry, and required skill digests. Complete when every anchor matches the current case.
2. **PLAN** — combine blackboard facts, dead ends, blockers, budgets, and graph-chain candidates into a typed plan. Complete when every task has a capability, dependency, scope hash, and completion criterion.
3. **DISPATCH** — select compatible registered workers and load each task's declared skills. Complete when dispatch events exist for all ready tasks.
4. **COLLECT** — accept one terminal typed result per task key and register artifact hashes. Complete when every dispatched task is terminal or explicitly timed out/cancelled.
5. **VERIFY** — validate evidence, freshness, graph prerequisites, conflicts, and proof deltas. Complete when every result is accepted, quarantined, or rejected with a reason.
6. **REPLAN or COMPLETE** — update candidate chains and choose the smallest useful next round. Complete when a new typed plan exists or the proof gate emits DONE/EXHAUSTED.
7. **CHECKPOINT** — append events and persist the resulting revision/hash. Complete when replay produces the same blackboard.
