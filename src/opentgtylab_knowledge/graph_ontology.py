"""Versioned attack-graph ontology for AI-readable chain retrieval."""
from __future__ import annotations

from dataclasses import dataclass

ONTOLOGY_VERSION = "1.0"


@dataclass(frozen=True)
class RelationRule:
    source_kinds: frozenset[str]
    target_kinds: frozenset[str]
    executable: bool = True


NODE_KINDS = frozenset({
    "case", "target", "asset", "endpoint", "technology", "version",
    "vulnerability", "technique", "primitive", "action", "observation",
    "evidence", "hypothesis", "mitigation", "waf", "cve", "proof_condition",
    "knowledge_source", "worker_run",
})

RELATION_RULES = {
    "REQUIRES": RelationRule(frozenset({"technique", "primitive", "action"}), frozenset({"technology", "version", "primitive", "observation", "technique"})),
    "PREREQUISITE": RelationRule(frozenset({"technique", "primitive", "action"}), frozenset({"technology", "version", "primitive", "observation", "technique"})),
    "ENABLES": RelationRule(frozenset({"target", "asset", "endpoint", "technology", "version", "vulnerability", "primitive", "observation", "technique", "evidence"}), frozenset({"vulnerability", "primitive", "technique", "action", "evidence", "observation"})),
    "AMPLIFIES": RelationRule(NODE_KINDS, NODE_KINDS),
    "PIVOTS_TO": RelationRule(frozenset({"primitive", "technique", "action"}), frozenset({"endpoint", "asset", "primitive", "technique", "action"})),
    "OBSERVABLE_VIA": RelationRule(NODE_KINDS, frozenset({"endpoint", "observation", "evidence"}), executable=False),
    "BLOCKED_BY": RelationRule(NODE_KINDS, frozenset({"mitigation", "waf", "observation"}), executable=False),
    "MITIGATED_BY": RelationRule(NODE_KINDS, frozenset({"mitigation", "waf"}), executable=False),
    "APPLICABLE_TO": RelationRule(frozenset({"vulnerability", "technique", "primitive", "action"}), frozenset({"technology", "version", "endpoint", "asset"}), executable=False),
    "EVIDENCE_FOR": RelationRule(frozenset({"evidence", "observation", "worker_run"}), NODE_KINDS, executable=False),
    "DERIVED_FROM": RelationRule(NODE_KINDS, frozenset({"knowledge_source", "observation", "evidence"}), executable=False),
    "VALIDATED_BY": RelationRule(NODE_KINDS, frozenset({"evidence", "worker_run", "observation"}), executable=False),
    "CONTRADICTS": RelationRule(NODE_KINDS, NODE_KINDS, executable=False),
    "SATISFIES": RelationRule(NODE_KINDS, frozenset({"proof_condition"}), executable=False),
    "OBSERVED_ON": RelationRule(frozenset({"observation", "technology", "version"}), frozenset({"target", "asset", "endpoint"}), executable=False),
}

EDGE_STATUSES = frozenset({"imported", "proposed", "validated", "blocked", "rejected"})
EXECUTION_RELATIONS = frozenset(name for name, rule in RELATION_RULES.items() if rule.executable)
