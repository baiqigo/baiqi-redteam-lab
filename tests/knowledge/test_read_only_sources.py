from __future__ import annotations

from pathlib import Path

import pytest

from opentgtylab_knowledge.read_only_sources import load_case, load_evidence_manifest, read_events


def test_event_case_materializes_without_source_changes(event_case: Path):
    events_path = event_case / "workflow.events.jsonl"
    before = events_path.read_bytes()
    state, source, diagnostics = load_case(event_case)
    assert source == "event_stream"
    assert state["workflow_id"] == "wf-demo"
    assert state["blockers"][0]["status"] == "rate_limited"
    assert events_path.read_bytes() == before
    assert diagnostics == ()


def test_tampered_event_chain_is_rejected(event_case: Path):
    events_path = event_case / "workflow.events.jsonl"
    text = events_path.read_text(encoding="utf-8").replace("rate_limited", "confirmed", 1)
    events_path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        read_events(events_path)


def test_manifest_rejects_traversal_secret_duplicate_id_and_bad_bytes(event_case: Path):
    (event_case / "evidence" / "manifest.json").write_text(
        '{"artifacts":[{"id":"ev-1","path":"../secret.txt","sha256":"' + "a" * 64 + '","metadata":{}},{"id":"ev-2","path":"safe.txt","sha256":"' + "b" * 64 + '","metadata":{"Authorization":"Bearer secret-token-value"}},{"id":"ev-3","path":"bad-bytes.txt","sha256":"' + "c" * 64 + '","bytes":"not-an-int","metadata":{}},{"id":"ev-3","path":"duplicate.txt","sha256":"' + "d" * 64 + '","metadata":{}}]}',
        encoding="utf-8",
    )
    evidence, diagnostics = load_evidence_manifest(event_case, "demo")
    assert evidence == ()
    assert {item.code for item in diagnostics} >= {"manifest_entry_rejected", "manifest_secret_rejected"}


def test_documented_exports_evidence_manifest_has_priority(repo: Path, event_case: Path):
    exports = repo / "exports" / "evidence" / "demo"
    exports.mkdir(parents=True)
    artifact = exports / "request.txt"
    artifact.write_text("safe evidence", encoding="utf-8")
    import hashlib
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    (exports / "manifest.json").write_text(
        '{"artifacts":[{"id":"ev-exports","path":"request.txt","sha256":"' + digest + '","bytes":13,"metadata":{}}]}',
        encoding="utf-8",
    )
    evidence, diagnostics = load_evidence_manifest(event_case, "demo", repo_root=repo)
    assert [item.evidence_id for item in evidence] == ["ev-exports"]
    assert evidence[0].exists is True
    assert not diagnostics
