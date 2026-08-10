from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def event(event_id: str, workflow_id: str, revision: int, previous: str, event_type: str, payload: dict) -> dict:
    value = {
        "event_id": event_id,
        "schema_version": "1.0",
        "workflow_id": workflow_id,
        "type": event_type,
        "timestamp": f"2026-08-09T00:00:0{revision}Z",
        "actor": "test",
        "payload": payload,
        "revision": revision,
        "previous_event_hash": previous,
    }
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    value["event_hash"] = hashlib.sha256(canonical.encode()).hexdigest()
    return value


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    for board in ("general", "ctf-website", "apk-reverse", "pe-reverse"):
        index = tmp_path / "kb" / board / "techniques" / "kb-index.json"
        index.parent.mkdir(parents=True)
        index.write_text(json.dumps({"version": "1.0", "purpose": board, "entries": [{"id": f"{board}-entry", "signals": [board, "signal"], "files": ["guide.md"], "priority": 7}]}), encoding="utf-8")
    return tmp_path


@pytest.fixture
def event_case(repo: Path) -> Path:
    case = repo / "cases" / "demo"
    case.mkdir(parents=True)
    initial = {
        "schema_version": "2.0", "workflow_id": "wf-demo", "slug": "demo",
        "case": {"slug": "demo"}, "phase": "intake", "policy": {"mode": "guided"},
        "observations": [{"id": "obs-demo", "evidence_id": "ev-demo"}], "findings": [], "blockers": [],
    }
    first = event("event-1", "wf-demo", 1, "", "workflow.created", {"state": initial})
    second = event("event-2", "wf-demo", 2, first["event_hash"], "orchestrator.stage.blocked", {"stage": "recon", "status": "rate_limited"})
    (case / "workflow.events.jsonl").write_text("\n".join(json.dumps(item) for item in (first, second)) + "\n", encoding="utf-8")
    evidence = case / "evidence"
    evidence.mkdir()
    artifact = evidence / "result.json"
    artifact.write_text('{"status":"ok"}', encoding="utf-8")
    artifact_digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    (evidence / "manifest.json").write_text(json.dumps({"schema_version": "1.0", "case": "demo", "artifacts": [{"id": "ev-demo", "path": "result.json", "sha256": artifact_digest, "bytes": artifact.stat().st_size, "tool": "fixture", "metadata": {}}]}), encoding="utf-8")
    return case
