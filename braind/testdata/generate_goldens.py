#!/usr/bin/env python3
"""Regenerate braind/testdata/golden/hashes.json from Python contracts."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from opentgtylab_orchestrator.contracts import (  # noqa: E402
    WorkerProgress,
    WorkerResult,
    WorkerTask,
    canonical_json,
    make_task_key,
    sha256_value,
)
from opentgtylab_orchestrator.merge import merge_results  # noqa: E402
from opentgtylab_orchestrator.termination import evaluate_termination  # noqa: E402
from opentgtylab_orchestrator.worker_protocol import encode_message  # noqa: E402


def main() -> None:
    vectors = []
    for name, val in [
        ("null", None),
        ("true", True),
        ("false", False),
        ("0", 0),
        ("1", 1),
        ("-1", -1),
        ("1.5", 1.5),
        ("empty_str", ""),
        ("hello", "hello"),
        ("zh", "你好"),
        ("empty_list", []),
        ("list", [1, 2, 3]),
        ("empty_obj", {}),
        ("obj", {"b": 2, "a": 1}),
        ("nested", {"nested": {"z": 1, "a": [3, 2, 1]}, "x": "y"}),
    ]:
        vectors.append(
            {
                "name": name,
                "input": val,
                "canonical_json": canonical_json(val),
                "sha256": sha256_value(val),
            }
        )

    task_keys = []
    for spec in [
        dict(workflow_id="wf-demo", round=1, capability="recon", input={}, scope_snapshot_hash="0" * 64),
        dict(
            workflow_id="wf-demo",
            round=2,
            capability="scan",
            input={"target": "https://example.com"},
            scope_snapshot_hash="a" * 64,
        ),
        dict(
            workflow_id="wf-中文",
            round=1,
            capability="map",
            input={"k": "v", "n": 1},
            scope_snapshot_hash="b" * 64,
        ),
    ]:
        task_keys.append({**spec, "task_key": make_task_key(**spec)})

    h = "a" * 64
    task = WorkerTask(
        workflow_id="wf-1",
        round=1,
        capability="web.recon.surface",
        input={"x": 1},
        case_revision=1,
        case_state_hash=h,
        scope_snapshot_hash=h,
        required_skills={"s": h},
        task_id="task-1",
    )
    result = WorkerResult(
        run_id="run-1",
        task_id="task-1",
        task_key=task.task_key,
        worker_id="w1",
        case_revision=1,
        case_state_hash=h,
        scope_snapshot_hash=h,
        skill_digests={"s": h},
        status="ok",
        summary="done",
        observations=({"observation_id": "o1", "note": "n"},),
    )
    progress = WorkerProgress(
        run_id="run-1",
        task_id="task-1",
        task_key=task.task_key,
        phase="running",
        message="go",
    )

    term = []
    st_done = {
        "objective": {"success_conditions": ["c1"]},
        "blackboard": {
            "evidence": [
                {"evidence_id": "e1", "reproducibility": "reproduced", "supports": ["c1"]}
            ]
        },
    }
    for name, state, executable, round_n, max_r in [
        ("done", st_done, 0, 1, 4),
        (
            "continue",
            {"objective": {"success_conditions": ["c1"]}, "blackboard": {"evidence": []}},
            2,
            1,
            4,
        ),
        (
            "exhausted_no_task",
            {"objective": {"success_conditions": ["c1"]}, "blackboard": {"evidence": []}},
            0,
            1,
            4,
        ),
        (
            "exhausted_budget",
            {"objective": {"success_conditions": ["c1"]}, "blackboard": {"evidence": []}},
            0,
            4,
            4,
        ),
    ]:
        d = evaluate_termination(state, executable_tasks=executable, round_number=round_n, max_rounds=max_r)
        term.append(
            {
                "name": name,
                "state": state,
                "executable_tasks": executable,
                "round_number": round_n,
                "max_rounds": max_r,
                "status": d.status,
                "reason": d.reason,
                "satisfied": list(d.satisfied),
                "missing": list(d.missing),
            }
        )

    _, decision = merge_results([task], [result])
    _, bad = merge_results([], [result])

    event = {
        "event_id": "evt-fixed",
        "schema_version": "1.0",
        "workflow_id": "wf-demo",
        "type": "supervisor.updated",
        "timestamp": "2026-01-01T00:00:00+00:00",
        "actor": "supervisor",
        "revision": 2,
        "previous_event_hash": "c" * 64,
        "payload": {"supervisor": {"status": "planned", "round_number": 0}},
    }
    event_hash = hashlib.sha256(canonical_json(event).encode()).hexdigest()

    out = {
        "canonical_vectors": vectors,
        "task_keys": task_keys,
        "worker": {
            "task": task.to_dict(),
            "task_key": task.task_key,
            "result_dict": result.to_dict(),
            "result_hash": result.result_hash,
            "progress_encoded": encode_message(progress),
            "result_encoded": encode_message(result),
        },
        "termination": term,
        "merge": {
            "accepted_merge_id": decision.merge_id,
            "accepted": list(decision.accepted_result_hashes),
            "quarantine_unknown": list(bad.quarantined),
        },
        "fixed_event": {**event, "event_hash": event_hash},
    }
    target = Path(__file__).resolve().parent / "golden" / "hashes.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
