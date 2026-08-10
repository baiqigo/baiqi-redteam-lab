from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from scripts.build_attack_graph import build
from opentgtylab_knowledge.attack_graph_store import load_attack_graph, search_attack_chains
from opentgtylab_knowledge.graph_validation import validate_attack_graph


def test_skill_manifests_build_valid_persistent_attack_graph(tmp_path):
    value = build(ROOT)
    output = tmp_path / "data" / "knowledge" / "attack-graph-v1.json"
    output.parent.mkdir(parents=True)
    output.write_text(json.dumps(value), encoding="utf-8")
    graph = load_attack_graph(tmp_path)
    assert len(graph.nodes) >= 10
    assert len(graph.edges) >= 10
    assert validate_attack_graph(graph) == []


def test_persistent_graph_returns_multi_hop_chain():
    graph = load_attack_graph(ROOT)
    results = []
    for node in graph.nodes:
        candidates = search_attack_chains(
            ROOT,
            {node.node_id},
            {"action", "primitive", "evidence", "observation"},
            observed_ids={node.node_id},
        )
        results.extend(item for item in candidates if len(item["edges"]) >= 2)
    assert results
    assert len(results[0]["node_ids"]) >= 3
