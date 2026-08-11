"""Build the configured execution-adapter inventory."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .adapters import AdapterRegistry, ExternalAdapter
from .adapters.kali import CatalogBroker, KaliCatalogAdapter


def load_runtime_manifest(path: Path) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if value.get("version") != "1.1" or value.get("runtime") != "brain":
        raise ValueError("Brain runtime manifest is invalid")
    if value.get("executor_boundary", {}).get("arbitrary_commands") is not False:
        raise ValueError("Brain runtime must disable arbitrary commands")
    return value


def build_adapter_registry(manifest: dict[str, Any], *, kali_catalog: dict[str, dict[str, Any]] | None = None, kali_broker: CatalogBroker | None = None) -> AdapterRegistry:
    registry = AdapterRegistry()
    configured = manifest.get("adapters", {})
    for adapter_id, value in sorted(configured.items()):
        if adapter_id == "kali":
            catalog = dict(kali_catalog or {})
            registry.register(KaliCatalogAdapter("kali", tuple(sorted(catalog)), catalog, kali_broker))
            continue
        required_env = value.get("required_env")
        required = (str(required_env),) if required_env else ()
        capabilities = tuple(str(item) for item in value.get("capabilities", ()))
        registry.register(ExternalAdapter(adapter_id, capabilities, required))
    return registry


def role_capability_index(manifest: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    result = {}
    for role in manifest.get("role_groups", []):
        role_id = str(role["id"])
        if role_id in result:
            raise ValueError(f"duplicate role group: {role_id}")
        result[role_id] = tuple(str(value) for value in role.get("capabilities", []))
    return result
