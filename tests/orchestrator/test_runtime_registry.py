from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from opentgtylab_orchestrator.runtime import build_adapter_registry, load_runtime_manifest, role_capability_index


def test_runtime_manifest_and_adapter_inventory():
    manifest = load_runtime_manifest(ROOT / "config" / "brain-runtime.json")
    roles = role_capability_index(manifest)
    assert {"mapper", "surface", "identity_authz", "validator"}.issubset(roles)
    registry = build_adapter_registry(manifest, kali_catalog={"probe": {"tool": "nmap_scan", "parameters": []}})
    statuses = {item.adapter_id: item.state for item in registry.statuses()}
    assert statuses["kali"] == "external_unavailable"
    assert statuses["hunter"] == "external_unavailable"
    assert statuses["burp"] == "external_unavailable"


def test_runtime_rejects_unsafe_manifest(tmp_path):
    manifest = {"version": "1.1", "runtime": "brain", "executor_boundary": {"arbitrary_commands": True}}
    path = tmp_path / "unsafe-runtime.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="arbitrary commands"):
        load_runtime_manifest(path)
