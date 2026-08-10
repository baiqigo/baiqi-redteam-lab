from __future__ import annotations

import json
import sys
from datetime import datetime, timezone


def emit(value):
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")), flush=True)


def main():
    task = json.loads(sys.stdin.readline())
    capability = task["capability"]
    worker_id = "fixture-recon@1" if capability == "web.recon.surface" else "fixture-sqli@1"
    emit({
        "contract_version": "1.0",
        "message_type": "worker.progress",
        "run_id": f"run-{task['task_id']}",
        "task_id": task["task_id"],
        "task_key": task["task_key"],
        "phase": "running",
        "message": f"executing {capability}",
        "metrics": {},
    })
    now = datetime.now(timezone.utc).isoformat()
    if capability == "web.recon.surface":
        observations = [{"observation_id": "obs-tech", "node_id": "tech-app", "kind": "technology", "value": "fixture-app"}]
        evidence = [{"evidence_id": "ev-recon", "supports": ["obs-tech"], "reproducibility": "fixture"}]
        graph_updates = [{"edge_id": "edge-tech-primitive", "status": "proposed"}]
        suggested = []
        summary = "fixture technology and endpoint mapped"
    else:
        observations = [{"observation_id": "obs-oracle", "node_id": "obs-oracle", "kind": "behavior", "value": "paired differential reproduced"}]
        evidence = [{"evidence_id": "ev-proof", "supports": ["proof-chain"], "reproducibility": "reproduced"}]
        graph_updates = [{"edge_id": "edge-primitive-action", "status": "validated", "evidence_ids": ["ev-proof"]}]
        suggested = []
        summary = "fixture oracle reproduced and proof linked"
    emit({
        "contract_version": "1.0",
        "message_type": "worker.result",
        "run_id": f"run-{task['task_id']}",
        "task_id": task["task_id"],
        "task_key": task["task_key"],
        "worker_id": worker_id,
        "case_revision": task["case_revision"],
        "case_state_hash": task["case_state_hash"],
        "scope_snapshot_hash": task["scope_snapshot_hash"],
        "skill_digests": task["required_skills"],
        "status": "ok",
        "summary": summary,
        "observations": observations,
        "hypotheses": [],
        "evidence": evidence,
        "artifacts": [],
        "graph_updates": graph_updates,
        "suggested_tasks": suggested,
        "metrics": {},
        "errors": [],
        "started_at": now,
        "finished_at": now,
    })


if __name__ == "__main__":
    main()
