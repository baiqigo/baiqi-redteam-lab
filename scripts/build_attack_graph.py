#!/usr/bin/env python3
"""Build the persistent attack graph from canonical Skill Manifests."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from opentgtylab_knowledge.ids import stable_id
from opentgtylab_knowledge.graph_ontology import RELATION_RULES
from opentgtylab_skills import SkillRegistry


RELATION_MAP = {
    "ENABLES": "ENABLES", "REQUIRES": "REQUIRES", "PREREQUISITE": "PREREQUISITE",
    "PIVOTS_TO": "PIVOTS_TO", "OBSERVABLE_VIA": "OBSERVABLE_VIA", "BLOCKED_BY": "BLOCKED_BY",
    "MITIGATED_BY": "MITIGATED_BY", "APPLICABLE_TO": "APPLICABLE_TO", "EVIDENCE_FOR": "EVIDENCE_FOR",
    "VALIDATED_BY": "VALIDATED_BY", "CONTRADICTS": "CONTRADICTS", "SATISFIES": "SATISFIES",
}


def node_kind(value: str) -> str:
    mapping = {
        "Target": "target", "Asset": "asset", "Endpoint": "endpoint", "Technology": "technology",
        "Version": "version", "Vulnerability": "vulnerability", "Technique": "technique",
        "Primitive": "primitive", "Action": "action", "Observation": "observation", "Evidence": "evidence",
        "Hypothesis": "hypothesis", "Mitigation": "mitigation", "WAF": "waf", "CVE": "cve",
        "ProofCondition": "proof_condition", "WorkerRun": "worker_run",
    }
    return mapping.get(value, "technique")


def build(root: Path) -> dict:
    registry = SkillRegistry.load(root / "skills-src")
    nodes: dict[str, dict] = {}
    edges: dict[str, dict] = {}

    def add_edge_if_valid(source: str, target: str, relation: str, manifest, confidence: float = 0.8) -> None:
        rule = RELATION_RULES[relation]
        if nodes[source]["kind"] not in rule.source_kinds or nodes[target]["kind"] not in rule.target_kinds:
            return
        edge_id = stable_id("attack-edge", {"source": source, "target": target, "relation": relation, "skill": manifest.skill_id})
        edges.setdefault(edge_id, {
            "edge_id": edge_id, "source": source, "target": target, "relation": relation,
            "confidence": confidence, "status": "imported",
            "properties": {"skill_id": manifest.skill_id, "verification_capability": manifest.capabilities()[0]},
            "evidence_ids": [manifest.digest],
        })

    for row in registry.index():
        manifest = registry.get(row["skill_id"])
        skill_node = f"skill:{manifest.skill_id}"
        nodes[skill_node] = {
            "node_id": skill_node, "kind": "technique", "label": manifest.data["metadata"]["title"],
            "properties": {"skill_id": manifest.skill_id, "skill_digest": manifest.digest, "semantic_score": 0.8},
            "evidence_ids": [],
        }
        consumed = []
        produced = []
        for name in manifest.data["graph"]["consumes"]:
            node_id = f"kind:{node_kind(name)}"
            nodes.setdefault(node_id, {"node_id": node_id, "kind": node_kind(name), "label": name, "properties": {}, "evidence_ids": []})
            consumed.append(node_id)
            add_edge_if_valid(skill_node, node_id, "APPLICABLE_TO", manifest)
        for name in manifest.data["graph"]["produces"]:
            node_id = f"kind:{node_kind(name)}"
            nodes.setdefault(node_id, {"node_id": node_id, "kind": node_kind(name), "label": name, "properties": {}, "evidence_ids": []})
            produced.append(node_id)
            add_edge_if_valid(skill_node, node_id, "ENABLES", manifest)
        for capability in manifest.data["capabilities"]:
            for required_capability in capability.get("requires", []):
                required_skill_id = registry.capability_owner(required_capability)
                if not required_skill_id:
                    continue
                required_node = f"skill:{required_skill_id}"
                if required_node in nodes:
                    add_edge_if_valid(skill_node, required_node, "REQUIRES", manifest)
        for source in consumed:
            add_edge_if_valid(source, skill_node, "ENABLES", manifest)
    return {"schema_version": "1.0", "ontology_version": "1.0", "nodes": sorted(nodes.values(), key=lambda item: item["node_id"]), "edges": sorted(edges.values(), key=lambda item: item["edge_id"])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", default=str(ROOT))
    parser.add_argument("--output", default="data/knowledge/attack-graph-v1.json")
    args = parser.parse_args()
    root = Path(args.repo_root).resolve()
    output = (root / args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    value = build(root)
    output.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "nodes": len(value["nodes"]), "edges": len(value["edges"])}))


if __name__ == "__main__":
    main()
