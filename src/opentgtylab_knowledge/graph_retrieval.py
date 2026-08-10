"""Deterministic bounded multi-hop attack-chain retrieval."""
from __future__ import annotations

from dataclasses import dataclass

from .contracts import AttackGraph, AttackPath
from .graph_ontology import EXECUTION_RELATIONS
from .graph_validation import validate_attack_graph


@dataclass(frozen=True)
class RetrievalWeights:
    semantic: float = 0.35
    confidence: float = 0.30
    evidence: float = 0.25
    depth_penalty: float = 0.10
    blocker_penalty: float = 1.0


def bounded_attack_paths(
    graph: AttackGraph,
    seed_ids: set[str],
    goal_kinds: set[str],
    *,
    semantic_scores: dict[str, float] | None = None,
    observed_ids: set[str] | None = None,
    max_depth: int = 4,
    limit: int = 10,
    weights: RetrievalWeights = RetrievalWeights(),
) -> list[AttackPath]:
    errors = validate_attack_graph(graph)
    if errors:
        raise ValueError("; ".join(errors))
    if not 1 <= max_depth <= 8 or not 1 <= limit <= 100:
        raise ValueError("retrieval bounds are invalid")
    nodes = {item.node_id: item for item in graph.nodes}
    semantic = semantic_scores or {}
    observed = observed_ids or set()
    adjacency: dict[str, list] = {}
    blockers_by_source: dict[str, list[str]] = {}
    prerequisites_by_source: dict[str, list[str]] = {}
    for edge in sorted(graph.edges, key=lambda item: (item.source, item.target, item.relation, item.edge_id)):
        if edge.relation in {"BLOCKED_BY", "MITIGATED_BY"} and edge.status != "rejected":
            blockers_by_source.setdefault(edge.source, []).append(edge.target)
        if edge.relation in {"REQUIRES", "PREREQUISITE"}:
            prerequisites_by_source.setdefault(edge.source, []).append(edge.target)
        if edge.relation in EXECUTION_RELATIONS and edge.status not in {"blocked", "rejected"}:
            adjacency.setdefault(edge.source, []).append(edge)

    frontier: list[tuple[tuple[str, ...], tuple, float]] = [((seed,), (), 0.0) for seed in sorted(seed_ids) if seed in nodes]
    results: list[AttackPath] = []
    while frontier:
        node_ids, edges, score = frontier.pop(0)
        current = node_ids[-1]
        node = nodes[current]
        missing = tuple(sorted({
            prerequisite
            for node_id in node_ids
            for prerequisite in prerequisites_by_source.get(node_id, ())
            if prerequisite not in observed and prerequisite not in node_ids
        }))
        blockers = tuple(sorted({
            blocker
            for node_id in node_ids
            for blocker in blockers_by_source.get(node_id, ())
        }))
        if node.kind in goal_kinds and edges:
            results.append(AttackPath(node_ids, edges, round(score, 8), missing, blockers))
        if len(edges) >= max_depth:
            continue
        for edge in adjacency.get(current, ()):
            if edge.target in node_ids:
                continue
            evidence_score = min(1.0, len(edge.evidence_ids) / 2.0)
            delta = (
                weights.semantic * semantic.get(edge.target, semantic.get(current, 0.0))
                + weights.confidence * edge.confidence
                + weights.evidence * evidence_score
                - weights.depth_penalty
                - (weights.blocker_penalty if blockers else 0.0)
            )
            frontier.append((node_ids + (edge.target,), edges + (edge,), score + delta))
        frontier.sort(key=lambda item: (-item[2], len(item[1]), item[0]))
    results.sort(key=lambda item: (-item.score, len(item.edges), item.node_ids))
    return results[:limit]
