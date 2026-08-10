from __future__ import annotations

from opentgtylab_knowledge.graph_projection import project_graph
from opentgtylab_knowledge.manifest import build_manifest


def test_graph_projection_is_deterministic_and_preserves_blockers(repo, event_case):
    first = project_graph(build_manifest(repo, event_case))
    second = project_graph(build_manifest(repo, event_case))
    assert first == second
    assert first["summary"]["node_count"] > 0
    assert any(item["kind"] == "blocker" for item in first["nodes"])
    assert not any(item["kind"] == "finding" for item in first["nodes"])
    assert any(edge["kind"] == "supported_by" and edge["evidence_ids"] == ["ev-demo"] for edge in first["edges"])
