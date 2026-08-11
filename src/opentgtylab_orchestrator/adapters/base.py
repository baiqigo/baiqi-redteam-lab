"""Execution adapter capability registry."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol

from ..contracts import WorkerResult, WorkerTask


class ExecutionAdapter(Protocol):
    adapter_id: str
    capabilities: tuple[str, ...]

    def status(self) -> "AdapterStatus": ...
    def execute(self, task: WorkerTask) -> WorkerResult: ...


@dataclass(frozen=True)
class AdapterStatus:
    adapter_id: str
    state: str
    reason: str = ""

    def __post_init__(self) -> None:
        if self.state not in {"ready", "external_unavailable", "blocked"}:
            raise ValueError("adapter status is invalid")


@dataclass(frozen=True)
class ExternalAdapter:
    adapter_id: str
    capabilities: tuple[str, ...]
    required_env: tuple[str, ...] = ()

    def status(self) -> AdapterStatus:
        missing = [name for name in self.required_env if not os.environ.get(name)]
        return AdapterStatus(self.adapter_id, "external_unavailable", "missing environment references: " + ", ".join(missing) if missing else "external service adapter is not connected")

    def execute(self, task: WorkerTask) -> WorkerResult:
        status = self.status()
        raise RuntimeError(f"adapter {self.adapter_id} is {status.state}: {status.reason}")


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, ExecutionAdapter] = {}

    def register(self, adapter: ExecutionAdapter) -> None:
        if adapter.adapter_id in self._adapters:
            raise ValueError(f"duplicate adapter: {adapter.adapter_id}")
        self._adapters[adapter.adapter_id] = adapter

    def resolve(self, adapter_id: str, capability: str) -> ExecutionAdapter:
        try:
            adapter = self._adapters[adapter_id]
        except KeyError as exc:
            raise KeyError(f"unknown adapter: {adapter_id}") from exc
        if capability not in adapter.capabilities:
            raise ValueError(f"adapter {adapter_id} does not expose {capability}")
        if adapter.status().state != "ready":
            status = adapter.status()
            raise RuntimeError(f"adapter {adapter_id} is {status.state}: {status.reason}")
        return adapter

    def statuses(self) -> list[AdapterStatus]:
        return [self._adapters[key].status() for key in sorted(self._adapters)]
