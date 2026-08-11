from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
for path in (ROOT, SRC):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from scripts.misc.workflow_state import WorkflowStore
from opentgtylab_orchestrator import AssetMap, AssetObservation, BrainControlPlane, BudgetLimit, Handoff, IdentityContext, PiCoordinator
from opentgtylab_orchestrator.budgets import BudgetExceeded, BudgetLedger
from opentgtylab_orchestrator.contracts import WorkerResult, WorkerTask, sha256_value
from opentgtylab_orchestrator.handoffs import validate_handoff
from opentgtylab_orchestrator.leases import issue_lease, validate_lease
from opentgtylab_orchestrator.merge import merge_results
from opentgtylab_orchestrator.adapters.kali import KaliCatalogAdapter


def create_case(path: Path) -> None:
    WorkflowStore(path).create("workflow-fixture", "map the fixture", ["https://例子.test/app?b=2&a=1"], lane="web")


def test_asset_map_normalizes_freezes_and_is_deterministic():
    asset_map = AssetMap("fixture", "scope-1")
    asset_id = asset_map.add_url("HTTPS://例子.test:443/app?b=2&a=1&a=2#x", "intake", in_scope=True)
    asset_map.ingest([AssetObservation("dns", "technology", "nginx", confidence=0.8)])
    asset_map.set_coverage("dns", 100)
    first = asset_map.snapshot(freeze=True)
    second = AssetMap("fixture", "scope-1", first).snapshot(freeze=True)
    assert asset_id.startswith("asset-")
    assert first["assets"][0]["value"] == "https://xn--fsqu00a.test/app?a=&b="
    assert first["revision"] == second["revision"]
    with pytest.raises(ValueError, match="frozen"):
        asset_map.ingest([AssetObservation("http", "status", "200")])


def test_identity_lease_budget_and_handoff_gates(tmp_path):
    create_case(tmp_path)
    control = BrainControlPlane(tmp_path)
    identity = IdentityContext(group_id="user_a", session_ref="session-ref-a", evidence_namespace="user-a")
    control.bind_identity(identity)
    assert control.identities.evidence_root("user_a").is_relative_to((tmp_path / "evidence").resolve())

    lease = issue_lease("task-1", "worker-a", 60, "nonce")
    validate_lease(lease, owner="worker-a", token_hash=lease.token_hash)
    with pytest.raises(ValueError, match="expired"):
        validate_lease(lease, owner="worker-a", token_hash=lease.token_hash, at=datetime.now(timezone.utc) + timedelta(minutes=2))

    ledger = BudgetLedger(BudgetLimit(requests=2, tool_calls=1))
    ledger.debit(BudgetLimit(requests=1, tool_calls=1))
    with pytest.raises(BudgetExceeded, match="requests"):
        ledger.debit(BudgetLimit(requests=2))

    task = WorkerTask("wf", 1, "web.recon.surface", {}, 1, "a" * 64, "b" * 64, {"s": "c" * 64}, "task-1", identity=identity, map_revision="map-1", scope_revision="scope-1")
    handoff = Handoff("handoff-1", "mapper", "surface", task.task_id, task.capability, "map-1", "scope-1", "user_a", confidence=0.8)
    validate_handoff(handoff, task, destination_capabilities={task.capability})


def test_deterministic_merge_quarantines_stale_identity():
    task = WorkerTask("wf", 1, "web.recon.surface", {}, 1, "a" * 64, "b" * 64, {"s": "c" * 64}, "task-1", map_revision="map-1", scope_revision="scope-1")
    base = dict(run_id="run-1", task_id=task.task_id, task_key=task.task_key, worker_id="worker", case_revision=1, case_state_hash="a" * 64, scope_snapshot_hash="b" * 64, skill_digests=task.required_skills, status="ok", summary="mapped", map_revision="map-1", scope_revision="scope-1")
    valid = WorkerResult(**base, observations=({"observation_id": "obs-1", "kind": "status", "value": "200"},))
    stale = WorkerResult(**{**base, "run_id": "run-2", "identity_group": "user_a"})
    merged, decision = merge_results([task], [stale, valid])
    assert [item["observation_id"] for item in merged["observations"]] == ["obs-1"]
    assert decision.accepted_result_hashes == (valid.result_hash,)
    assert decision.quarantined and "identity_group" in decision.quarantined[0]["reason"]


def test_kali_adapter_rejects_shell_and_unknown_parameters():
    task = WorkerTask("wf", 1, "probe", {"parameters": {"target": "fixture"}}, 1, "a" * 64, "b" * 64, {"s": "c" * 64}, "task-1")
    shell = KaliCatalogAdapter("kali", ("probe",), {"probe": {"tool": "shell_exec", "parameters": ["target"]}}, lambda name, args: {})
    with pytest.raises(ValueError, match="approved typed"):
        shell.execute(task)
    strict = KaliCatalogAdapter("kali", ("probe",), {"probe": {"tool": "nmap_scan", "parameters": []}}, lambda name, args: {})
    with pytest.raises(ValueError, match="unknown Kali"):
        strict.execute(task)


def test_pi_coordinator_requires_knowledge_and_parses_typed_decision():
    class Event:
        payload = {"id": "req-1", "result": {"status": "CONTINUE", "role_group": "mapper", "capability": "web.recon.surface", "reason": "map gap", "bounded_input": {}, "proof_requirement": "surface"}}

    class Host:
        def __init__(self): self.sent = None
        def prompt(self, text, request_id): self.sent = (text, request_id)
        def events(self, timeout=0.1): return iter([Event()])

    host = Host(); coordinator = PiCoordinator(host, "plan only")
    with pytest.raises(ValueError, match="knowledge gate"):
        coordinator.plan({"knowledge": {}}, "bad")
    decision = coordinator.plan({"knowledge": {"knowledge_completed": True}}, "req-1")
    assert decision.role_group == "mapper"
    assert len(decision.plan_hash) == 64
    assert host.sent[1] == "req-1"


def test_control_plane_materializes_new_events(tmp_path):
    create_case(tmp_path)
    control = BrainControlPlane(tmp_path)
    control.revise_scope({"targets": ["https://fixture.test"], "allowed_actions": ["observe"], "constraints": []})
    asset_map = control.open_map()
    asset_map.add_url("https://fixture.test", "intake", in_scope=True)
    state = control.persist_map(asset_map, freeze=True)
    assert state["map"]["status"] == "frozen"
    assert state["map_revision"].startswith("map-")
    assert state["scope_revision"].startswith("scope-")
