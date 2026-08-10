"""Capability-aware worker registry."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from opentgtylab_skills import SkillRegistry

from .contracts import WorkerResult, WorkerTask


class WorkerAdapter(Protocol):
    worker_id: str
    capabilities: tuple[str, ...]
    cli: str

    def execute(self, task: WorkerTask) -> WorkerResult: ...


@dataclass(frozen=True)
class WorkerBinding:
    adapter: WorkerAdapter
    skill_id: str
    skill_digest: str


class WorkerRegistry:
    def __init__(self, skills: SkillRegistry):
        self.skills = skills
        self._workers: dict[str, list[WorkerAdapter]] = {}

    def register(self, adapter: WorkerAdapter) -> None:
        for capability in adapter.capabilities:
            existing = self._workers.setdefault(capability, [])
            if any(item.worker_id == adapter.worker_id for item in existing):
                raise ValueError(f"duplicate worker binding: {adapter.worker_id}")
            existing.append(adapter)
            existing.sort(key=lambda item: item.worker_id)

    def resolve(self, capability: str, context: dict) -> WorkerBinding:
        candidates = self._workers.get(capability, [])
        if not candidates:
            raise KeyError(f"no worker for capability: {capability}")
        for adapter in candidates:
            try:
                skill = self.skills.route(capability, adapter.cli, context)
            except ValueError:
                continue
            return WorkerBinding(adapter, skill.skill_id, skill.digest)
        raise ValueError(f"no compatible worker satisfies {capability} preconditions")

    def capabilities(self) -> tuple[str, ...]:
        return tuple(sorted(self._workers))
