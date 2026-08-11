"""Identity-group isolation for orchestration tasks."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from .contracts import IdentityContext


class IdentityRegistry:
    def __init__(self, case_root: Path, values: dict[str, Any] | None = None) -> None:
        self.case_root = Path(case_root).resolve()
        self._identities: dict[str, IdentityContext] = {}
        for group_id, value in (values or {}).items():
            self.bind(IdentityContext(group_id=group_id, **{key: item for key, item in value.items() if key != "group_id"}))
        if "anonymous" not in self._identities:
            self.bind(IdentityContext())

    def bind(self, identity: IdentityContext) -> IdentityContext:
        namespace = (self.case_root / "evidence" / identity.evidence_namespace).resolve()
        namespace.relative_to((self.case_root / "evidence").resolve())
        existing = self._identities.get(identity.group_id)
        if existing is not None and existing != identity:
            raise ValueError(f"identity group already bound: {identity.group_id}")
        self._identities[identity.group_id] = identity
        return identity

    def get(self, group_id: str) -> IdentityContext:
        try:
            return self._identities[group_id]
        except KeyError as exc:
            raise KeyError(f"identity group is not bound: {group_id}") from exc

    def evidence_root(self, group_id: str) -> Path:
        identity = self.get(group_id)
        return (self.case_root / "evidence" / identity.evidence_namespace).resolve()

    def snapshot(self) -> dict[str, dict[str, str]]:
        return {key: asdict(value) for key, value in sorted(self._identities.items())}
