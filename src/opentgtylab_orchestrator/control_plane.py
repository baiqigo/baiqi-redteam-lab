"""Deep control-plane interface over the canonical WorkflowStore."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from .blackboard import CaseBlackboard
from .budgets import BudgetLedger
from .contracts import BudgetLimit, Handoff, IdentityContext, MergeDecision, WorkerLease, WorkerTask
from .identity import IdentityRegistry
from .mapping import AssetMap, AssetObservation


class BrainControlPlane:
    def __init__(self, case_dir: Path) -> None:
        self.blackboard = CaseBlackboard(case_dir)
        state = self.blackboard.load()
        self.identities = IdentityRegistry(case_dir, state.get("identity_groups", {}))

    def bind_identity(self, identity: IdentityContext) -> dict[str, Any]:
        bound = self.identities.bind(identity)
        _, state = self.blackboard.store.append("identity.bound", {"identity": asdict(bound)}, actor="brain-control-plane")
        return state

    def open_map(self) -> AssetMap:
        state = self.blackboard.load()
        return AssetMap(str(state.get("slug", "")), str(state.get("scope_revision") or self.blackboard.snapshot()["scope_hash"]), state.get("map", {}))

    def persist_map(self, asset_map: AssetMap, *, freeze: bool = False) -> dict[str, Any]:
        value = asset_map.snapshot(freeze=freeze)
        event_type = "map.frozen" if freeze else "map.revised"
        _, state = self.blackboard.store.append(event_type, {"map": value}, actor="brain-control-plane")
        return state

    def revise_scope(self, scope: dict[str, Any]) -> dict[str, Any]:
        from .contracts import sha256_value
        revision = "scope-" + sha256_value(scope)[:16]
        _, state = self.blackboard.store.append("scope.revised", {"scope": scope, "scope_revision": revision}, actor="brain-control-plane")
        return state

    def create_task(self, task: WorkerTask) -> dict[str, Any]:
        _, state = self.blackboard.store.append("task.created", {"task": task.to_dict()}, actor="brain-control-plane")
        return state

    def record_lease(self, task_id: str, lease: WorkerLease, *, expected_revision: int | None = None) -> dict[str, Any]:
        _, state = self.blackboard.store.append("task.leased", {"task_id": task_id, "lease": asdict(lease)}, actor="brain-control-plane", expected_revision=expected_revision)
        return state

    def debit_budget(self, budget_id: str, limit: BudgetLimit, debit: BudgetLimit) -> BudgetLimit:
        state = self.blackboard.load()
        used = BudgetLimit(**state.get("budgets", {}).get(budget_id, {}).get("used", {}))
        total = BudgetLedger(limit, used).debit(debit)
        self.blackboard.store.append("budget.debited", {"budget_id": budget_id, "debit": asdict(debit)}, actor="brain-control-plane")
        return total

    def record_handoff(self, handoff: Handoff) -> dict[str, Any]:
        _, state = self.blackboard.store.append("handoff.recorded", {"handoff": handoff.to_dict()}, actor="brain-control-plane")
        return state

    def record_merge(self, decision: MergeDecision) -> dict[str, Any]:
        _, state = self.blackboard.store.append("merge.applied", {"merge_decision": decision.to_dict()}, actor="brain-control-plane")
        return state

    def create_operator_task(self, task_id: str, requirement: str, identity_group: str, resume_from: str) -> dict[str, Any]:
        task = {"task_id": task_id, "requirement": requirement, "identity_group": identity_group, "resume_from": resume_from, "status": "waiting"}
        _, state = self.blackboard.store.append("operator_task.created", {"operator_task": task}, actor="brain-control-plane")
        return state
