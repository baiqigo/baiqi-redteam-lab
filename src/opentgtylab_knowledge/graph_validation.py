"""Validate attack graph structure and evidence promotion rules."""
from __future__ import annotations

from .contracts import AttackEdge, AttackGraph
from .graph_ontology import EDGE_STATUSES, NODE_KINDS, RELATION_RULES


def validate_attack_graph(graph: AttackGraph) -> list[str]:
    errors: list[str] = []
    nodes = {node.node_id: node for node in graph.nodes}
    if len(nodes) != len(graph.nodes):
        errors.append("duplicate attack node ID")
    edge_ids: set[str] = set()
    for node in graph.nodes:
        if not node.node_id or node.kind not in NODE_KINDS:
            errors.append(f"invalid attack node: {node.node_id}")
    for edge in graph.edges:
        if edge.edge_id in edge_ids:
            errors.append(f"duplicate attack edge ID: {edge.edge_id}")
        edge_ids.add(edge.edge_id)
        source, target = nodes.get(edge.source), nodes.get(edge.target)
        if source is None or target is None:
            errors.append(f"attack edge endpoint missing: {edge.edge_id}")
            continue
        rule = RELATION_RULES.get(edge.relation)
        if rule is None:
            errors.append(f"unknown attack relation: {edge.relation}")
            continue
        if source.kind not in rule.source_kinds or target.kind not in rule.target_kinds:
            errors.append(f"invalid relation endpoints: {edge.edge_id}")
        if edge.status not in EDGE_STATUSES or not 0.0 <= edge.confidence <= 1.0:
            errors.append(f"invalid relation state: {edge.edge_id}")
        if edge.status == "validated" and not edge.evidence_ids:
            errors.append(f"validated relation lacks evidence: {edge.edge_id}")
    return errors


def promote_edge(edge: AttackEdge, evidence_ids: tuple[str, ...]) -> AttackEdge:
    if edge.status in {"blocked", "rejected"}:
        raise ValueError("blocked or rejected edge cannot be promoted")
    evidence = tuple(sorted(set(edge.evidence_ids).union(evidence_ids)))
    if not evidence:
        raise ValueError("edge promotion requires evidence")
    return AttackEdge(
        edge_id=edge.edge_id,
        source=edge.source,
        target=edge.target,
        relation=edge.relation,
        confidence=edge.confidence,
        status="validated",
        properties=dict(edge.properties),
        evidence_ids=evidence,
    )
