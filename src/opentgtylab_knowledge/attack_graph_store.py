"""Persist and query the attack graph for hybrid chain retrieval."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .contracts import AttackEdge, AttackGraph, AttackNode, to_dict
from .graph_retrieval import bounded_attack_paths

DEFAULT_ATTACK_GRAPH = Path("data/knowledge/attack-graph-v1.json")


def load_attack_graph(repo_root: Path) -> AttackGraph:
    path = Path(repo_root) / DEFAULT_ATTACK_GRAPH
    if not path.exists():
        return AttackGraph()
    value = json.loads(path.read_text(encoding="utf-8"))
    return AttackGraph(
        nodes=tuple(AttackNode(
            node_id=str(item["node_id"]), kind=str(item["kind"]), label=str(item.get("label", item["node_id"])),
            properties=dict(item.get("properties", {})), evidence_ids=tuple(item.get("evidence_ids", ())),
        ) for item in value.get("nodes", [])),
        edges=tuple(AttackEdge(
            edge_id=str(item["edge_id"]), source=str(item["source"]), target=str(item["target"]), relation=str(item["relation"]),
            confidence=float(item.get("confidence", 1.0)), status=str(item.get("status", "imported")),
            properties=dict(item.get("properties", {})), evidence_ids=tuple(item.get("evidence_ids", ())),
        ) for item in value.get("edges", [])),
    )


def search_attack_chains(
    repo_root: Path,
    seed_ids: set[str],
    goal_kinds: set[str],
    *,
    observed_ids: set[str] | None = None,
    semantic_scores: dict[str, float] | None = None,
    max_hops: int = 4,
    limit: int = 8,
) -> list[dict[str, Any]]:
    graph = load_attack_graph(repo_root)
    paths = bounded_attack_paths(
        graph, seed_ids, goal_kinds,
        observed_ids=observed_ids, semantic_scores=semantic_scores,
        max_depth=max_hops, limit=limit,
    )
    return [to_dict(item) for item in paths]
