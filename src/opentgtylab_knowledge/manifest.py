"""Deterministic normalization of KB and case sources."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .contracts import Diagnostic, KnowledgeRecord, LicenseStatus, Provenance, RecordStatus, to_dict
from .ids import canonical_json, sha256_bytes, sha256_file, stable_id
from .read_only_sources import load_case, load_evidence_manifest
from .validation import classify_status, redact_mapping, validate_record

BOARD_PATHS = {
    "general": "kb/general/techniques/kb-index.json",
    "ctf-website": "kb/ctf-website/techniques/kb-index.json",
    "apk-reverse": "kb/apk-reverse/techniques/kb-index.json",
    "pe-reverse": "kb/pe-reverse/techniques/kb-index.json",
}
MANIFEST_VERSION = "1.0"


def _record_from_entry(repo_root: Path, board: str, index: dict[str, Any], entry: dict[str, Any]) -> KnowledgeRecord:
    entry_id = str(entry.get("id", "")).strip()
    if not entry_id:
        raise ValueError("KB entry ID is required")
    signals = tuple(sorted({str(item).strip() for item in entry.get("signals", []) if str(item).strip()}, key=str.lower))
    files = tuple(sorted({str(item).replace("\\", "/") for item in entry.get("files", []) if str(item).strip()}))
    source_path = BOARD_PATHS[board]
    content = canonical_json({"signals": signals, "files": files, "priority": int(entry.get("priority", 0) or 0)})
    provenance = Provenance(
        source_type="kb_index",
        source_ref=source_path,
        source_sha256=sha256_file(repo_root / source_path),
    )
    record = KnowledgeRecord(
        record_id=stable_id("kb", {"board": board, "entry_id": entry_id, "content": content}),
        kind="kb_technique",
        title=f"{board}:{entry_id}",
        content=content,
        status=RecordStatus.REFERENCE,
        provenance=provenance,
        source_path=source_path,
        signals=signals,
        priority=int(entry.get("priority", 0) or 0),
        content_sha256=sha256_bytes(content.encode("utf-8")),
        license_status=LicenseStatus.UNKNOWN,
        metadata={"board": board, "entry_id": entry_id, "files": files, "index_version": str(index.get("version", "")), "purpose": str(index.get("purpose", ""))},
    )
    validate_record(record)
    return record


def load_kb_records(repo_root: Path) -> tuple[tuple[KnowledgeRecord, ...], tuple[Diagnostic, ...]]:
    repo_root = repo_root.resolve()
    records: list[KnowledgeRecord] = []
    diagnostics: list[Diagnostic] = []
    for board, relative_index in sorted(BOARD_PATHS.items()):
        index_path = repo_root / relative_index
        if not index_path.is_file():
            diagnostics.append(Diagnostic("kb_index_missing", f"missing {relative_index}", source_ref=relative_index))
            continue
        try:
            index = json.loads(index_path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            diagnostics.append(Diagnostic("kb_index_invalid", str(exc), severity="error", source_ref=relative_index))
            continue
        entries = index.get("entries", []) if isinstance(index, dict) else []
        if not isinstance(entries, list):
            diagnostics.append(Diagnostic("kb_entries_invalid", "entries must be an array", severity="error", source_ref=relative_index))
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                diagnostics.append(Diagnostic("kb_entry_invalid", "entry must be an object", source_ref=relative_index))
                continue
            try:
                records.append(_record_from_entry(repo_root, board, index, entry))
            except ValueError as exc:
                diagnostics.append(Diagnostic("kb_entry_rejected", str(exc), source_ref=relative_index))
    return tuple(sorted(records, key=lambda item: item.record_id)), tuple(sorted(diagnostics, key=lambda item: (item.code, item.source_ref, item.message)))


def _case_records(
    case_dir: Path,
    state: dict[str, Any],
    source_kind: str,
    known_evidence_ids: set[str],
) -> tuple[KnowledgeRecord, ...]:
    case_slug = str(state.get("slug") or state.get("case", {}).get("slug") or case_dir.name)
    workflow_id = str(state.get("workflow_id", ""))
    revision = len(state.get("history", []))
    provenance = Provenance(
        source_type=source_kind,
        source_ref=f"cases/{case_dir.name}",
        case_slug=case_slug,
        workflow_id=workflow_id,
        workflow_revision=revision,
        event_ids=tuple(str(item.get("event_id", "")) for item in state.get("history", []) if isinstance(item, dict)),
    )
    records: list[KnowledgeRecord] = []
    groups = (("observations", RecordStatus.OBSERVATION), ("observations_add", RecordStatus.OBSERVATION), ("blockers", RecordStatus.BLOCKER), ("attempted_hypotheses", RecordStatus.CANDIDATE), ("hypotheses", RecordStatus.CANDIDATE), ("findings", RecordStatus.CANDIDATE), ("next_steps", RecordStatus.OBSERVATION))
    for field, default_status in groups:
        values = state.get(field, [])
        if not isinstance(values, list):
            continue
        for index, value in enumerate(values):
            normalized = redact_mapping(value)
            text = normalized if isinstance(normalized, str) else canonical_json(normalized)
            status = classify_status(normalized.get("status", "") if isinstance(normalized, dict) else "")
            if default_status is RecordStatus.BLOCKER:
                status = RecordStatus.BLOCKER
            title = str(normalized.get("title") or normalized.get("id") or field) if isinstance(normalized, dict) else field
            declared_evidence = ()
            if isinstance(normalized, dict):
                raw_evidence = normalized.get("evidence_ids", normalized.get("evidence_id", []))
                if isinstance(raw_evidence, str):
                    raw_evidence = [raw_evidence]
                if isinstance(raw_evidence, list):
                    declared_evidence = tuple(
                        sorted({str(item) for item in raw_evidence if str(item) in known_evidence_ids})
                    )
            record_provenance = Provenance(
                source_type=provenance.source_type,
                source_ref=provenance.source_ref,
                case_slug=provenance.case_slug,
                workflow_id=provenance.workflow_id,
                workflow_revision=provenance.workflow_revision,
                event_ids=provenance.event_ids,
                evidence_ids=declared_evidence,
            )
            record = KnowledgeRecord(
                record_id=stable_id("case", {"case": case_slug, "field": field, "index": index, "content": text}),
                kind=f"case_{field.rstrip('s')}",
                title=title,
                content=text,
                status=status,
                provenance=record_provenance,
                content_sha256=sha256_bytes(text.encode("utf-8")),
                metadata={"field": field, "index": index},
            )
            validate_record(record)
            records.append(record)
    return tuple(records)


def build_manifest(repo_root: Path, case_dir: Path | None = None) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    kb_records, diagnostics = load_kb_records(repo_root)
    case_records: tuple[KnowledgeRecord, ...] = ()
    evidence = ()
    case_slug = ""
    if case_dir is not None:
        state, source_kind, case_diagnostics = load_case(case_dir)
        case_slug = str(state.get("slug") or state.get("case", {}).get("slug") or Path(case_dir).name)
        evidence, evidence_diagnostics = load_evidence_manifest(
            Path(case_dir), case_slug, repo_root=repo_root,
        )
        case_records = _case_records(
            Path(case_dir), state, source_kind,
            {item.evidence_id for item in evidence},
        )
        diagnostics += case_diagnostics + evidence_diagnostics
    records = tuple(sorted(kb_records + case_records, key=lambda item: item.record_id))
    artifact = {
        "schema_version": MANIFEST_VERSION,
        "contract": "knowledge-manifest-v1",
        "case_slug": case_slug,
        "records": [to_dict(record) for record in records],
        "evidence": [to_dict(item) for item in evidence],
        "diagnostics": [to_dict(item) for item in sorted(diagnostics, key=lambda item: (item.code, item.source_ref, item.message))],
    }
    artifact["manifest_sha256"] = sha256_bytes(canonical_json(artifact).encode("utf-8"))
    return artifact
