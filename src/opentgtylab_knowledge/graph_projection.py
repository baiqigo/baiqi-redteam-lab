"""Pure, rebuildable graph projection for normalized knowledge artifacts."""
from __future__ import annotations

from collections import deque
from typing import Any

from .contracts import GraphEdge, GraphNode, RecordStatus, to_dict
from .ids import canonical_json, sha256_bytes, stable_id

GRAPH_VERSION = "1.0"


def _node(kind: str, label: str, properties: dict[str, Any] | None = None, evidence_ids: tuple[str, ...] = ()) -> GraphNode:
    properties = properties or {}
    return GraphNode(
        node_id=stable_id("node", {"kind": kind, "label": label, "properties": properties}),
        kind=kind,
        label=label,
        properties=properties,
        evidence_ids=tuple(sorted(set(evidence_ids))),
    )


def _edge(source: str, target: str, kind: str, properties: dict[str, Any] | None = None, evidence_ids: tuple[str, ...] = ()) -> GraphEdge:
    properties = properties or {}
    return GraphEdge(
        edge_id=stable_id("edge", {"source": source, "target": target, "kind": kind, "properties": properties}),
        source=source,
        target=target,
        kind=kind,
        properties=properties,
        evidence_ids=tuple(sorted(set(evidence_ids))),
    )


def project_graph(manifest: dict[str, Any]) -> dict[str, Any]:
    """Create a deterministic graph without treating blockers as findings."""
    nodes: dict[str, GraphNode] = {}
    edges: dict[str, GraphEdge] = {}

    def add_node(node: GraphNode) -> GraphNode:
        nodes[node.node_id] = node
        return node

    def add_edge(edge: GraphEdge) -> None:
        edges[edge.edge_id] = edge

    case_slug = str(manifest.get("case_slug", ""))
    case = add_node(_node("case", case_slug or "knowledge-base", {"case_slug": case_slug}))
    evidence_nodes: dict[str, GraphNode] = {}
    for evidence in manifest.get("evidence", []):
        if not isinstance(evidence, dict):
            continue
        evidence_id = str(evidence.get("evidence_id", ""))
        if not evidence_id:
            continue
        item = add_node(_node("evidence", evidence_id, {"path": evidence.get("path", ""), "sha256": evidence.get("sha256", ""), "exists": bool(evidence.get("exists", False))}, (evidence_id,)))
        evidence_nodes[evidence_id] = item
        add_edge(_edge(case.node_id, item.node_id, "has_evidence", evidence_ids=(evidence_id,)))

    technique_nodes: dict[str, GraphNode] = {}
    for record in manifest.get("records", []):
        if not isinstance(record, dict):
            continue
        status = str(record.get("status", "observation"))
        kind = str(record.get("kind", "record"))
        title = str(record.get("title", kind))
        provenance = record.get("provenance", {}) if isinstance(record.get("provenance"), dict) else {}
        evidence_ids = tuple(str(item) for item in provenance.get("evidence_ids", []) if str(item))
        node_kind = "blocker" if status == RecordStatus.BLOCKER.value else "finding" if kind == "case_finding" and status == RecordStatus.CONFIRMED.value else "observation"
        if kind == "kb_technique":
            node_kind = "technique"
        item = add_node(_node(node_kind, title, {"record_id": record.get("record_id", ""), "status": status, "source_path": record.get("source_path", ""), "priority": record.get("priority", 0)}, evidence_ids))
        add_edge(_edge(case.node_id, item.node_id, "references" if node_kind == "technique" else "observed", evidence_ids=evidence_ids))
        if node_kind == "technique":
            technique_nodes[str(record.get("record_id", ""))] = item
        for evidence_id in evidence_ids:
            if evidence_id in evidence_nodes:
                add_edge(_edge(item.node_id, evidence_nodes[evidence_id].node_id, "supported_by", evidence_ids=(evidence_id,)))

    for record in manifest.get("records", []):
        if not isinstance(record, dict) or str(record.get("kind")) != "kb_technique":
            continue
        metadata = record.get("metadata", {}) if isinstance(record.get("metadata"), dict) else {}
        source = technique_nodes.get(str(record.get("record_id", "")))
        if source is None:
            continue
        for signal in metadata.get("signals", record.get("signals", [])):
            signal_node = add_node(_node("signal", str(signal)))
            add_edge(_edge(source.node_id, signal_node.node_id, "matches_signal"))

    ordered_nodes = sorted(nodes.values(), key=lambda item: item.node_id)
    ordered_edges = sorted(edges.values(), key=lambda item: item.edge_id)
    graph = {
        "schema_version": GRAPH_VERSION,
        "contract": "graph-projection-v1",
        "case_slug": case_slug,
        "manifest_sha256": str(manifest.get("manifest_sha256", "")),
        "nodes": [to_dict(item) for item in ordered_nodes],
        "edges": [to_dict(item) for item in ordered_edges],
        "summary": {"node_count": len(ordered_nodes), "edge_count": len(ordered_edges)},
    }
    graph["graph_sha256"] = sha256_bytes(canonical_json(graph).encode("utf-8"))
    return graph


def neighborhood(graph: dict[str, Any], node_id: str, depth: int) -> dict[str, Any]:
    nodes = {str(item.get("node_id", "")): item for item in graph.get("nodes", []) if isinstance(item, dict)}
    if node_id not in nodes:
        raise KeyError("graph node not found")
    adjacency: dict[str, set[str]] = {key: set() for key in nodes}
    for edge in graph.get("edges", []):
        if not isinstance(edge, dict):
            continue
        source, target = str(edge.get("source", "")), str(edge.get("target", ""))
        if source in adjacency and target in adjacency:
            adjacency[source].add(target)
            adjacency[target].add(source)
    seen = {node_id}
    queue = deque([(node_id, 0)])
    while queue:
        current, current_depth = queue.popleft()
        if current_depth >= depth:
            continue
        for target in sorted(adjacency.get(current, ())):
            if target not in seen:
                seen.add(target)
                queue.append((target, current_depth + 1))
    return {
        "nodes": [nodes[key] for key in sorted(seen)],
        "edges": [edge for edge in graph.get("edges", []) if isinstance(edge, dict) and str(edge.get("source")) in seen and str(edge.get("target")) in seen],
    }
