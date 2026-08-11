"""Deterministic, idempotent merge for validated worker results."""
from __future__ import annotations

from collections.abc import Iterable

from .contracts import MergeDecision, WorkerResult, WorkerTask, sha256_value


def _stable_id(item: dict, prefix: str) -> str:
    for key in (f"{prefix}_id", "id", "observation_id", "evidence_id", "artifact_id", "edge_id", "node_id"):
        if item.get(key):
            return str(item[key])
    return prefix + "-" + sha256_value(item)[:16]


def merge_results(tasks: Iterable[WorkerTask], results: Iterable[WorkerResult], *, known_result_hashes: set[str] | None = None) -> tuple[dict, MergeDecision]:
    task_by_key = {task.task_key: task for task in tasks}
    known = set(known_result_hashes or ())
    accepted: list[WorkerResult] = []
    quarantined: list[dict[str, str]] = []
    for result in sorted(results, key=lambda item: (item.task_key, item.result_hash)):
        if result.result_hash in known:
            continue
        task = task_by_key.get(result.task_key)
        if task is None:
            quarantined.append({"result_hash": result.result_hash, "reason": "unknown_task"})
            continue
        try:
            result.validate_against(task)
        except ValueError as exc:
            quarantined.append({"result_hash": result.result_hash, "reason": str(exc)})
            continue
        accepted.append(result)
        known.add(result.result_hash)

    merged: dict[str, list[dict]] = {key: [] for key in ("observations", "hypotheses", "evidence", "artifacts", "graph_updates", "suggested_tasks")}
    seen: dict[str, set[str]] = {key: set() for key in merged}
    for result in accepted:
        for key in merged:
            for item in getattr(result, key):
                identifier = _stable_id(item, key.rstrip("s"))
                if identifier in seen[key]:
                    continue
                seen[key].add(identifier)
                merged[key].append(dict(item))
    for key in merged:
        merged[key].sort(key=lambda item: _stable_id(item, key.rstrip("s")))

    decision_body = {"accepted": [item.result_hash for item in accepted], "quarantined": quarantined, "created_tasks": sorted(_stable_id(item, "task") for item in merged["suggested_tasks"])}
    decision = MergeDecision(
        merge_id="merge-" + sha256_value(decision_body)[:16],
        accepted_result_hashes=tuple(decision_body["accepted"]),
        quarantined=tuple(quarantined),
        created_task_ids=tuple(decision_body["created_tasks"]),
    )
    return merged, decision
