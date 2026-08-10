"""Normalize heterogeneous online case state into one offline surface contract."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_json_ref(value: Any, base_dir: Path | None = None) -> Any:
    if not isinstance(value, str):
        return value
    candidates = []
    if base_dir:
        candidates.append(base_dir / value)
    candidates.extend([Path.cwd() / value, Path(__file__).resolve().parents[2] / value])
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return {}
    return value


def normalize_case(state: dict[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    surface = state.get("surface") if isinstance(state.get("surface"), dict) else {}
    inventory = load_json_ref(surface.get("js_api_inventory"), base_dir)
    if not isinstance(inventory, dict):
        inventory = {}
    endpoints = list(inventory.get("endpoints", []))
    for item in surface.get("endpoints", []) or []:
        if isinstance(item, dict) and item not in endpoints:
            endpoints.append(item)
    params = dict(surface.get("api_parameter_map", {}))
    for endpoint in endpoints:
        if isinstance(endpoint, dict) and endpoint.get("path") and endpoint.get("parameters"):
            raw = endpoint["parameters"]
            params.setdefault(endpoint["path"], [x.strip() for x in raw.split(",")] if isinstance(raw, str) else raw)
    evidence = state.get("evidence", state.get("evidence_paths", []))
    if not isinstance(evidence, list):
        evidence = []
    blockers = list(state.get("blockers", []))
    observations = list(state.get("observations", []))
    observations.extend(state.get("observations_add", []) or [])
    capabilities = list(state.get("capabilities", []))
    capabilities.extend(state.get("capabilities_add", []) or [])
    return {
        "case_id": state.get("case_id") or state.get("slug") or state.get("case_slug"),
        "phase": state.get("phase") or state.get("status") or "intake",
        "observations": sorted(set(map(str, observations))),
        "capabilities": sorted(set(map(str, capabilities))),
        "blockers": sorted(set(map(str, blockers))),
        "surface": {
            "endpoints": endpoints,
            "parameters": params,
            "token_storage": inventory.get("token_storage", surface.get("token_storage", [])),
            "ports": surface.get("ports", state.get("ports", [])),
            "traffic": surface.get("traffic", state.get("traffic", [])),
            "inventory": inventory,
        },
        "evidence": evidence,
    }
