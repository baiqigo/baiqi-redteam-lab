"""Read-only loaders for canonical and compatibility case sources."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from .contracts import Diagnostic, EvidenceRef
from .ids import confined_path, sha256_file
from .validation import contains_secret, validate_sha256


def _canonical_event_hash(event: dict[str, Any]) -> str:
    unsigned = {key: value for key, value in event.items() if key != "event_hash"}
    encoded = json.dumps(
        unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def read_events(path: Path) -> tuple[list[dict[str, Any]], tuple[Diagnostic, ...]]:
    """Validate a workflow event chain in memory without repairing any files."""
    if not path.is_file():
        raise FileNotFoundError(f"workflow events not found: {path}")
    events: list[dict[str, Any]] = []
    diagnostics: list[Diagnostic] = []
    previous_hash = ""
    expected_revision = 1
    workflow_id = ""
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid workflow event JSON at line {line_number}") from exc
        if not isinstance(event, dict):
            raise ValueError(f"workflow event at line {line_number} must be an object")
        if event.get("event_hash") != _canonical_event_hash(event):
            raise ValueError(f"workflow event hash mismatch at line {line_number}")
        if event.get("revision") != expected_revision:
            raise ValueError(f"workflow revision mismatch at line {line_number}")
        if event.get("previous_event_hash", "") != previous_hash:
            raise ValueError(f"workflow previous hash mismatch at line {line_number}")
        current_workflow_id = str(event.get("workflow_id", ""))
        if not current_workflow_id:
            raise ValueError(f"workflow ID missing at line {line_number}")
        if workflow_id and workflow_id != current_workflow_id:
            raise ValueError(f"workflow ID mismatch at line {line_number}")
        workflow_id = current_workflow_id
        previous_hash = str(event["event_hash"])
        expected_revision += 1
        events.append(event)
    if not events:
        raise ValueError("workflow event stream is empty")
    return events, tuple(diagnostics)


def materialize_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Materialize the supported canonical event vocabulary without filesystem writes."""
    state: dict[str, Any] | None = None
    history: list[dict[str, str]] = []
    list_fields = {
        "hypothesis.added": ("hypotheses", "hypothesis"),
        "decision.recorded": ("decisions", "decision"),
        "tool_run.recorded": ("tool_runs", "tool_run"),
        "dead_end.recorded": ("dead_ends", "dead_end"),
        "evidence.registered": ("evidence", "evidence"),
        "finding.promoted": ("findings", "finding"),
        "checkpoint.created": ("checkpoints", "checkpoint"),
    }
    for event in events:
        event_type = str(event.get("type", ""))
        payload = event.get("payload", {})
        if not isinstance(payload, dict):
            raise ValueError("workflow event payload must be an object")
        if event_type == "workflow.created":
            candidate = payload.get("state")
            if not isinstance(candidate, dict):
                raise ValueError("workflow.created requires payload.state")
            state = deepcopy(candidate)
            for field in (
                "assets", "artifacts", "signals", "hypotheses", "decisions",
                "tool_runs", "evidence", "findings", "dead_ends", "blockers",
                "checkpoints", "next_steps",
            ):
                state.setdefault(field, [])
        elif state is None:
            raise ValueError("workflow.created must be the first event")
        elif event_type in list_fields:
            field, payload_key = list_fields[event_type]
            value = payload.get(payload_key)
            if value is not None:
                state.setdefault(field, []).append(deepcopy(value))
        elif event_type == "phase.transitioned":
            state["phase"] = payload.get("phase", payload.get("to", state.get("phase", "intake")))
        elif event_type == "policy.changed" and isinstance(payload.get("policy"), dict):
            state["policy"] = deepcopy(payload["policy"])
        elif event_type == "orchestrator.observations.updated":
            state.setdefault("orchestrator", {}).setdefault("observations", {}).update(
                deepcopy(payload.get("observations", {}))
            )
        elif event_type == "orchestrator.stage.blocked":
            state.setdefault("blockers", []).append(
                {"stage": payload.get("stage", ""), "status": payload.get("status", "blocked")}
            )
        state["updated_at"] = event.get("timestamp", "")
        history.append({
            "event_id": str(event.get("event_id", "")),
            "type": event_type,
            "timestamp": str(event.get("timestamp", "")),
        })
    if state is None:
        raise ValueError("workflow event stream is empty")
    state["history"] = history
    state.setdefault("workflow_id", events[0]["workflow_id"])
    state.setdefault("case", {"slug": state.get("slug", "")})
    return state


def load_case(case_dir: Path) -> tuple[dict[str, Any], str, tuple[Diagnostic, ...]]:
    """Load canonical workflow files, falling back to legacy state only when absent."""
    case_dir = case_dir.resolve()
    events_path = case_dir / "workflow.events.jsonl"
    workflow_path = case_dir / "workflow.json"
    legacy_path = case_dir / "state.json"
    if events_path.exists():
        events, diagnostics = read_events(events_path)
        state = materialize_events(events)
        if workflow_path.exists():
            diagnostics += (Diagnostic("workflow_cache_present", "workflow.json retained as canonical cache"),)
        return state, "event_stream", diagnostics
    if workflow_path.is_file():
        return json.loads(workflow_path.read_text(encoding="utf-8-sig")), "workflow_cache", ()
    if legacy_path.is_file():
        return (
            json.loads(legacy_path.read_text(encoding="utf-8-sig")),
            "legacy_state",
            (Diagnostic("legacy_state", "state.json used because canonical workflow files are absent"),),
        )
    raise FileNotFoundError(f"no workflow.json, workflow.events.jsonl, or state.json in {case_dir}")


def _safe_evidence_path(evidence_root: Path, value: str) -> Path:
    return confined_path(evidence_root, value)


def load_evidence_manifest(
    case_dir: Path,
    case_slug: str,
    repo_root: Path | None = None,
) -> tuple[tuple[EvidenceRef, ...], tuple[Diagnostic, ...]]:
    """Read case evidence metadata without creating or changing a manifest."""
    case_dir = case_dir.resolve()
    manifest_candidates = []
    if repo_root is not None:
        manifest_candidates.append(repo_root.resolve() / "exports" / "evidence" / case_slug / "manifest.json")
    manifest_candidates.extend((case_dir / "evidence" / "manifest.json", case_dir / "evidence_manifest.json"))
    manifest_path = next((path for path in manifest_candidates if path.is_file()), None)
    if manifest_path is None:
        return (), (Diagnostic("manifest_missing", "no case evidence manifest found"),)
    raw = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    artifacts = raw.get("artifacts", []) if isinstance(raw, dict) else []
    if not isinstance(artifacts, list):
        raise ValueError("evidence manifest artifacts must be an array")
    evidence_root = manifest_path.parent.resolve()
    refs: list[EvidenceRef] = []
    diagnostics: list[Diagnostic] = []
    seen: set[tuple[str, str]] = set()
    seen_ids: set[str] = set()
    for index, item in enumerate(artifacts):
        if not isinstance(item, dict):
            diagnostics.append(Diagnostic("manifest_entry_invalid", f"artifact {index} is not an object"))
            continue
        if contains_secret(item.get("metadata", {})):
            diagnostics.append(Diagnostic("manifest_secret_rejected", f"artifact {index} metadata contains secret-like material"))
            continue
        try:
            evidence_id = str(item["id"])
            if not evidence_id or evidence_id in seen_ids:
                raise ValueError("evidence ID must be unique and non-empty")
            seen_ids.add(evidence_id)
            relative = str(item["path"])
            digest = str(item["sha256"])
            byte_count = int(item.get("bytes", 0) or 0)
            if byte_count < 0:
                raise ValueError("evidence bytes must be non-negative")
            validate_sha256(digest)
            target = _safe_evidence_path(evidence_root, relative)
        except (KeyError, TypeError, ValueError) as exc:
            diagnostics.append(Diagnostic("manifest_entry_rejected", str(exc)))
            continue
        key = (relative.replace("\\", "/"), digest)
        if key in seen:
            continue
        seen.add(key)
        exists = target.is_file()
        if exists and sha256_file(target) != digest:
            diagnostics.append(Diagnostic("evidence_hash_mismatch", f"{relative} does not match manifest digest"))
            exists = False
        refs.append(EvidenceRef(
            evidence_id=evidence_id,
            case_slug=case_slug,
            path=relative.replace("\\", "/"),
            sha256=digest,
            artifact_type=str(item.get("type", "tool-output")),
            tool=str(item.get("tool", "")),
            finding_id=str(item.get("finding_id") or ""),
            bytes=byte_count,
            exists=exists,
        ))
    return tuple(sorted(refs, key=lambda item: (item.path, item.sha256))), tuple(diagnostics)
