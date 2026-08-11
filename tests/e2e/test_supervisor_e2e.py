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

from scripts.misc.workflow_state import WorkflowStore, validate_events
from opentgtylab_knowledge import AttackEdge, AttackGraph, AttackNode
from opentgtylab_knowledge.graph_retrieval import bounded_attack_paths
from opentgtylab_orchestrator.factory import build_supervisor
from opentgtylab_orchestrator import AttackGraphRetriever, CaseBlackboard, LocalSupervisor, WorkerRegistry
from opentgtylab_orchestrator.subprocess_adapter import SubprocessWorker
from opentgtylab_skills import SkillRegistry


def attack_graph() -> AttackGraph:
    return AttackGraph(
        nodes=(
            AttackNode("tech-app", "technology", "Fixture application", {"seed": True, "semantic_score": 0.9}),
            AttackNode("primitive-sqli", "primitive", "SQL semantic differential", {"semantic_score": 0.8}),
            AttackNode("obs-oracle", "observation", "Reproduced oracle", {"verification_capability": "web.sqli.validate"}),
            AttackNode("action-proof", "action", "Produce proof", {"semantic_score": 0.7}),
        ),
        edges=(
            AttackEdge("edge-tech-primitive", "tech-app", "primitive-sqli", "ENABLES", confidence=0.9, evidence_ids=("kb-1",)),
            AttackEdge("edge-requires-oracle", "primitive-sqli", "obs-oracle", "REQUIRES", confidence=0.95, evidence_ids=("kb-2",)),
            AttackEdge("edge-primitive-action", "primitive-sqli", "action-proof", "PIVOTS_TO", confidence=0.9, evidence_ids=("kb-3",)),
        ),
    )


def worker_config(path: Path) -> Path:
    fixture = ROOT / "tests" / "fixtures" / "orchestrator" / "fixture_worker.py"
    graph_path = path.with_name("fixture-attack-graph.json")
    graph = attack_graph()
    graph_path.write_text(json.dumps({
        "nodes": [
            {"node_id": item.node_id, "kind": item.kind, "label": item.label, "properties": item.properties, "evidence_ids": list(item.evidence_ids)}
            for item in graph.nodes
        ],
        "edges": [
            {"edge_id": item.edge_id, "source": item.source, "target": item.target, "relation": item.relation, "confidence": item.confidence, "status": item.status, "properties": item.properties, "evidence_ids": list(item.evidence_ids)}
            for item in graph.edges
        ],
    }), encoding="utf-8")
    value = {
        "version": "1.0",
        "max_concurrency": 2,
        "attack_graph_path": str(graph_path),
        "workers": [
            {"worker_id": "fixture-recon@1", "adapter": "kali_catalog", "capabilities": ["web.recon.surface"], "catalog": {"web.recon.surface": {"tool": "http_probe", "parameters": ["target"]}}, "timeout_seconds": 30},
            {"worker_id": "fixture-sqli@1", "adapter": "kali_catalog", "capabilities": ["web.sqli.validate"], "catalog": {"web.sqli.validate": {"tool": "sqlmap_scan", "parameters": ["target"]}}, "timeout_seconds": 30},
        ],
    }
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def make_runner(case_dir: Path, max_rounds: int = 3) -> LocalSupervisor:
    skills = SkillRegistry.load(ROOT / "skills-src")
    workers = WorkerRegistry(skills)
    fixture = ROOT / "tests" / "fixtures" / "orchestrator" / "fixture_worker.py"
    workers.register(SubprocessWorker("fixture-recon@1", ("web.recon.surface",), (sys.executable, str(fixture)), cwd=ROOT))
    workers.register(SubprocessWorker("fixture-sqli@1", ("web.sqli.validate",), (sys.executable, str(fixture)), cwd=ROOT))
    return LocalSupervisor(CaseBlackboard(case_dir), workers, AttackGraphRetriever(attack_graph()), max_rounds=max_rounds)


def create_case(case_dir: Path) -> None:
    store = WorkflowStore(case_dir)
    store.create("fixture", "prove the multi-hop fixture chain", ["https://fixture.invalid"], lane="web", mode="autopilot")
    store.append("objective.updated", {"objective": {"text": "prove the multi-hop fixture chain", "success_conditions": [{"id": "proof-chain", "kind": "runtime_proof", "description": "reproduce the fixture oracle"}], "proof_types": ["runtime_proof"]}})


def test_graph_retrieval_exposes_missing_prerequisite():
    paths = bounded_attack_paths(attack_graph(), {"tech-app"}, {"action"}, observed_ids={"tech-app"})
    assert paths
    assert paths[0].node_ids == ("tech-app", "primitive-sqli", "action-proof")
    assert paths[0].missing_prerequisites == ("obs-oracle",)


def test_production_factory_rejects_host_command_workers(tmp_path):
    case_dir = tmp_path / "cases" / "factory-fixture"
    create_case(case_dir)
    config = worker_config(tmp_path / "workers.json")
    config_value = json.loads(config.read_text(encoding="utf-8"))
    for worker in config_value["workers"]:
        worker.pop("adapter")
        worker["command"] = [sys.executable, "fixture_worker.py"]
    config.write_text(json.dumps(config_value), encoding="utf-8")
    import pytest
    with pytest.raises(ValueError, match="kali_catalog"):
        build_supervisor(ROOT, case_dir, 3, config)


def test_end_to_end_two_round_replan_proof_and_resume(tmp_path):
    case_dir = tmp_path / "cases" / "fixture"
    create_case(case_dir)
    first = make_runner(case_dir).run(["web.recon.surface"])
    assert first.decision.status == "DONE"
    assert first.rounds == 2
    state = first.state
    assert set(state["blackboard"]["completed_capabilities"]) == {"web.recon.surface", "web.sqli.validate"}
    assert state["last_proof_materialization"]["status"] == "DONE"
    before = len(validate_events(case_dir / "workflow.events.jsonl"))

    resumed = make_runner(case_dir).run(["web.recon.surface"])
    assert resumed.decision.status == "DONE"
    after = len(validate_events(case_dir / "workflow.events.jsonl"))
    assert after > before
    results = resumed.state["blackboard"]["results"]
    assert len(results) == 2
    assert all(len(deliveries) == 1 for deliveries in results.values())
