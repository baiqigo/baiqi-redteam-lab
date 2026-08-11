"""Catalog-only Kali execution adapter with an injected broker."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from ..contracts import WorkerResult, WorkerTask
from .base import AdapterStatus


CatalogBroker = Callable[[str, dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class KaliCatalogAdapter:
    adapter_id: str
    capabilities: tuple[str, ...]
    catalog: dict[str, dict[str, Any]]
    broker: CatalogBroker | None = None

    @property
    def worker_id(self) -> str:
        return self.adapter_id

    @property
    def cli(self) -> str:
        return "generic"

    def status(self) -> AdapterStatus:
        return AdapterStatus(self.adapter_id, "ready" if self.broker is not None else "external_unavailable", "" if self.broker is not None else "Kali MCP broker is not connected")

    def execute(self, task: WorkerTask) -> WorkerResult:
        if task.capability not in self.capabilities or task.capability not in self.catalog:
            raise ValueError("capability is not present in the approved Kali catalog")
        if self.broker is None:
            raise RuntimeError("Kali MCP broker is not connected")
        definition = self.catalog[task.capability]
        tool_name = str(definition.get("tool", ""))
        if not tool_name or tool_name in {"shell_exec", "powershell_exec"}:
            raise ValueError("catalog capability does not resolve to an approved typed Kali tool")
        parameters = dict(task.input.get("parameters", {}))
        allowed = set(definition.get("parameters", []))
        unknown = set(parameters) - allowed
        if unknown:
            raise ValueError(f"unknown Kali parameters: {', '.join(sorted(unknown))}")
        response = self.broker(tool_name, parameters)
        status = str(response.get("status", "ok"))
        if status not in {"ok", "partial", "blocked", "failed", "cancelled"}:
            status = "failed"
        return WorkerResult(
            run_id=str(response.get("run_id", f"run-{task.task_id}")),
            task_id=task.task_id, task_key=task.task_key, worker_id=self.adapter_id,
            case_revision=task.case_revision, case_state_hash=task.case_state_hash,
            scope_snapshot_hash=task.scope_snapshot_hash, skill_digests=task.required_skills,
            status=status, summary=str(response.get("summary", "Kali catalog execution completed")),
            identity_group=task.identity.group_id, map_revision=task.map_revision,
            scope_revision=task.scope_revision, lease_id=task.lease.lease_id if task.lease else "",
            observations=tuple(response.get("observations", ())), evidence=tuple(response.get("evidence", ())),
            artifacts=tuple(response.get("artifacts", ())), metrics=dict(response.get("metrics", {})),
            errors=tuple(response.get("errors", ())), started_at=str(response.get("started_at", "")),
            finished_at=str(response.get("finished_at", "")),
        )
