"""Attack-graph retrieval adapter used by the supervisor."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from opentgtylab_knowledge.contracts import AttackGraph
from opentgtylab_knowledge.graph_retrieval import bounded_attack_paths

from .contracts import sha256_value


@dataclass(frozen=True)
class AttackGraphRetriever:
    graph: AttackGraph
    goal_kinds: frozenset[str] = frozenset({"action", "proof_condition"})

    def retrieve(self, case_state: dict[str, Any]) -> dict[str, Any]:
        board = case_state.get("blackboard", {})
        observations = board.get("observations", [])
        observed_ids = {
            str(item.get("node_id"))
            for item in observations
            if isinstance(item, dict) and item.get("node_id")
        }
        seeds = set(observed_ids)
        if not seeds:
            seeds = {
                item.node_id for item in self.graph.nodes
                if item.properties.get("seed") is True
            }
        semantic_scores = {
            item.node_id: float(item.properties.get("semantic_score", 0.0))
            for item in self.graph.nodes
        }
        paths = bounded_attack_paths(
            self.graph,
            seeds,
            set(self.goal_kinds),
            semantic_scores=semantic_scores,
            observed_ids=observed_ids,
            max_depth=4,
            limit=8,
        )
        nodes = {item.node_id: item for item in self.graph.nodes}
        next_capabilities: list[str] = []
        for path in paths:
            candidates = path.missing_prerequisites or (path.node_ids[-1],)
            for node_id in candidates:
                capability = nodes[node_id].properties.get("verification_capability")
                if capability:
                    next_capabilities.append(str(capability))
        knowledge_body = {
            "case_id": case_state.get("slug", ""),
            "map_revision": case_state.get("map_revision", ""),
            "scope_revision": case_state.get("scope_revision", ""),
            "observed_ids": sorted(observed_ids),
            "paths": [list(path.node_ids) for path in paths],
            "next_capabilities": list(dict.fromkeys(next_capabilities)),
            "source": "attack_graph",
        }
        return {
            "knowledge_completed": True,
            "knowledge_source": "attack_graph",
            "knowledge_hash": sha256_value(knowledge_body),
            "case_id": knowledge_body["case_id"],
            "map_revision": knowledge_body["map_revision"],
            "scope_revision": knowledge_body["scope_revision"],
            "paths": [
                {
                    "node_ids": list(path.node_ids),
                    "edge_ids": [edge.edge_id for edge in path.edges],
                    "score": path.score,
                    "missing_prerequisites": list(path.missing_prerequisites),
                    "blockers": list(path.blockers),
                }
                for path in paths
            ],
            "next_capabilities": list(dict.fromkeys(next_capabilities)),
        }
