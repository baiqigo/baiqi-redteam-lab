"""Event-sourced view of supervisor case state."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from scripts.misc.workflow_state import WorkflowStore, validate_events

from .contracts import WorkerResult, sha256_value


class CaseBlackboard:
    def __init__(self, case_dir: Path):
        self.case_dir = Path(case_dir).resolve()
        self.store = WorkflowStore(self.case_dir)

    def load(self) -> dict[str, Any]:
        return self.store.load()

    def revision(self) -> int:
        return len(validate_events(self.store.events_path))

    def state_hash(self) -> str:
        return sha256_value(self.load())

    def snapshot(self) -> dict[str, Any]:
        state = self.load()
        return {
            "revision": self.revision(),
            "state_hash": sha256_value(state),
            "scope_hash": sha256_value(state.get("scope", {})),
            "state": state,
        }

    def ingest(self, result: WorkerResult, dispatch_snapshot: dict[str, Any] | None = None, *, task: Any | None = None) -> tuple[bool, dict[str, Any]]:
        if task is not None:
            try:
                result.validate_against(task, case_root=self.case_dir)
            except ValueError:
                snapshot = self.snapshot()
                board = deepcopy(snapshot["state"].get("blackboard", {}))
                board.setdefault("quarantined_result_hashes", []).append(result.result_hash)
                _, state = self.store.append("blackboard.updated", {"blackboard": board}, actor="supervisor")
                return False, state
        snapshot = self.snapshot()
        anchors = dispatch_snapshot or snapshot
        board = deepcopy(snapshot["state"].get("blackboard", {}))
        results = board.setdefault("results", {})
        task_results = results.setdefault(result.task_key, [])
        existing_hashes = {item.get("result_hash") for item in task_results}
        if result.result_hash in existing_hashes:
            return False, snapshot["state"]
        accepted = bool(
            result.case_revision == anchors["revision"]
            and result.case_state_hash == anchors["state_hash"]
            and result.scope_snapshot_hash == anchors["scope_hash"]
        )
        record = {
            "result_hash": result.result_hash,
            "run_id": result.run_id,
            "task_id": result.task_id,
            "worker_id": result.worker_id,
            "status": result.status,
            "accepted": accepted,
            "summary": result.summary,
            "observations": list(result.observations),
            "hypotheses": list(result.hypotheses),
            "evidence": list(result.evidence),
            "artifacts": list(result.artifacts),
            "graph_updates": list(result.graph_updates),
            "suggested_tasks": list(result.suggested_tasks),
        }
        task_results.append(record)
        if accepted:
            board.setdefault("completed_task_keys", []).append(result.task_key)
            board["completed_task_keys"] = sorted(set(board["completed_task_keys"]))
            board.setdefault("observations", []).extend(record["observations"])
            board.setdefault("evidence", []).extend(record["evidence"])
            board.setdefault("graph_updates", []).extend(record["graph_updates"])
            board.setdefault("suggested_tasks", []).extend(record["suggested_tasks"])
        else:
            board.setdefault("quarantined_result_hashes", []).append(result.result_hash)
        _, state = self.store.append("blackboard.updated", {"blackboard": board}, actor=result.worker_id)
        return accepted, state

    def update_supervisor(self, value: dict[str, Any]) -> dict[str, Any]:
        _, state = self.store.append("supervisor.updated", {"supervisor": value}, actor="supervisor")
        return state

    def record_retrieval(self, value: dict[str, Any]) -> dict[str, Any]:
        _, state = self.store.append("retrieval.completed", {"retrieval": value}, actor="supervisor")
        return state

    def record_proof(self, value: dict[str, Any]) -> dict[str, Any]:
        _, state = self.store.append("proof.materialized", {"proof_materialization": value}, actor="supervisor")
        return state
