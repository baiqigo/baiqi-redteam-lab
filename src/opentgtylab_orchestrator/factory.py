"""Build a production supervisor from versioned worker configuration."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from opentgtylab_knowledge.attack_graph_store import load_attack_graph
from opentgtylab_knowledge.contracts import AttackEdge, AttackGraph, AttackNode
from opentgtylab_skills import SkillRegistry

from .adapters.kali import CatalogBroker, KaliCatalogAdapter
from .blackboard import CaseBlackboard
from .retrieval import AttackGraphRetriever
from .supervisor import LocalSupervisor
from .workers import WorkerRegistry


def load_worker_config(path: Path) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if value.get("version") != "1.0" or not isinstance(value.get("workers"), list):
        raise ValueError("worker registry config is invalid")
    return value


def _load_configured_graph(repo_root: Path, config: dict[str, Any]) -> AttackGraph:
    graph_path = config.get("attack_graph_path")
    if not graph_path:
        return load_attack_graph(repo_root)
    path = (repo_root / str(graph_path)).resolve() if not Path(graph_path).is_absolute() else Path(graph_path).resolve()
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


def build_supervisor(repo_root: Path, case_dir: Path, max_rounds: int, config_path: Path, broker: CatalogBroker | None = None) -> LocalSupervisor:
    repo_root = Path(repo_root).resolve()
    config = load_worker_config(config_path)
    skills = SkillRegistry.load(repo_root / "skills-src")
    registry = WorkerRegistry(skills)
    for item in config["workers"]:
        if item.get("adapter") != "kali_catalog":
            raise ValueError("only kali_catalog worker adapters are permitted")
        capabilities = tuple(str(value) for value in item["capabilities"])
        if not capabilities or any(value.startswith(("shell", "host", "subprocess")) for value in capabilities):
            raise ValueError("worker capabilities must be catalogued Kali capabilities")
        catalog = {str(key): dict(value) for key, value in item.get("catalog", {}).items()}
        if set(capabilities) - set(catalog):
            raise ValueError("every worker capability requires an explicit catalog definition")
        registry.register(KaliCatalogAdapter(
            adapter_id=str(item["worker_id"]),
            capabilities=capabilities,
            catalog=catalog,
            broker=broker,
        ))
    graph = _load_configured_graph(repo_root, config)
    return LocalSupervisor(
        CaseBlackboard(case_dir), registry, AttackGraphRetriever(graph),
        max_rounds=max_rounds,
        max_concurrency=int(config.get("max_concurrency", 4)),
    )
