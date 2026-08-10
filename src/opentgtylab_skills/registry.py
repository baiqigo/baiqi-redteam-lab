"""Load and route provider-neutral skill manifests."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

API_VERSION = "open-tgtylab.dev/v1"


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _get_path(value: dict[str, Any], path: str) -> Any:
    current: Any = value
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _condition_matches(condition: dict[str, Any], context: dict[str, Any]) -> bool:
    actual = _get_path(context, str(condition["field"]))
    expected = condition.get("value")
    operator = condition["operator"]
    if operator == "exists":
        return (actual is not None) is bool(expected)
    if operator == "equals":
        return actual == expected
    if operator == "contains":
        return expected in actual if isinstance(actual, (str, list, tuple, set, dict)) else False
    if operator == "in":
        return actual in expected if isinstance(expected, (list, tuple, set)) else False
    raise ValueError(f"unsupported condition operator: {operator}")


@dataclass(frozen=True)
class SkillManifest:
    path: Path
    data: dict[str, Any]
    digest: str

    @property
    def skill_id(self) -> str:
        return str(self.data["metadata"]["id"])

    @property
    def version(self) -> str:
        return str(self.data["metadata"]["version"])

    def capabilities(self) -> tuple[str, ...]:
        return tuple(str(item["id"]) for item in self.data["capabilities"])

    def supports_cli(self, cli: str) -> bool:
        return any(item.get("cli") == cli for item in self.data["compatibleWorkers"])

    def blocking_preconditions(self, context: dict[str, Any]) -> list[str]:
        return [str(item["id"]) for item in self.data["preconditions"] if item["severity"] == "block" and not _condition_matches(item, context)]


class SkillRegistry:
    def __init__(self, manifests: list[SkillManifest]):
        self._manifests = {item.skill_id: item for item in manifests}
        if len(self._manifests) != len(manifests):
            raise ValueError("duplicate skill ID")
        owners: dict[str, str] = {}
        for manifest in manifests:
            for capability in manifest.capabilities():
                if capability in owners:
                    raise ValueError(f"capability {capability} owned by multiple skills")
                owners[capability] = manifest.skill_id
        self._capabilities = owners

    @classmethod
    def load(cls, root: Path) -> "SkillRegistry":
        manifests = []
        for path in sorted(root.glob("**/manifest.yaml")):
            data = json.loads(path.read_text(encoding="utf-8"))
            _validate_shape(data, path)
            manifests.append(SkillManifest(path, data, hashlib.sha256(_canonical(data).encode("utf-8")).hexdigest()))
        return cls(manifests)

    def get(self, skill_id: str) -> SkillManifest:
        try:
            return self._manifests[skill_id]
        except KeyError as exc:
            raise KeyError(f"unknown skill: {skill_id}") from exc

    def route(self, capability: str, cli: str, context: dict[str, Any]) -> SkillManifest:
        skill_id = self._capabilities.get(capability)
        if not skill_id:
            raise KeyError(f"no skill owns capability: {capability}")
        manifest = self.get(skill_id)
        if not manifest.supports_cli(cli):
            raise ValueError(f"skill {skill_id} does not support {cli}")
        blockers = manifest.blocking_preconditions(context)
        if blockers:
            raise ValueError(f"skill preconditions blocked: {', '.join(blockers)}")
        return manifest

    def capability_owner(self, capability: str) -> str | None:
        return self._capabilities.get(capability)

    def index(self) -> list[dict[str, Any]]:
        return [{"skill_id": item.skill_id, "version": item.version, "digest": item.digest, "capabilities": list(item.capabilities())} for item in sorted(self._manifests.values(), key=lambda value: value.skill_id)]


def _validate_shape(data: dict[str, Any], path: Path) -> None:
    required = {"apiVersion", "kind", "metadata", "capabilities", "inputs", "preconditions", "allowedTools", "procedure", "outputs", "evidence", "stopConditions", "graph", "compatibleWorkers"}
    if set(data) != required:
        raise ValueError(f"manifest fields are invalid: {path}")
    if data["apiVersion"] != API_VERSION or data["kind"] != "SkillManifest":
        raise ValueError(f"manifest version or kind is invalid: {path}")
    metadata = data["metadata"]
    if not metadata.get("id") or not metadata.get("version"):
        raise ValueError(f"manifest metadata is incomplete: {path}")
    if not data["capabilities"] or not data["procedure"] or not data["compatibleWorkers"]:
        raise ValueError(f"manifest has no executable route: {path}")
