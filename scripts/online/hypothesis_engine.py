"""Generate a hypothesis queue from structured case observations."""
from __future__ import annotations

from typing import Any

from case_loader import normalize_case


def generate_hypotheses(state: dict[str, Any], base_dir=None) -> list[dict[str, Any]]:
    state = normalize_case(state, base_dir)
    observations = {str(x).lower() for x in state.get("observations", [])}
    hypotheses: list[dict[str, Any]] = []
    endpoints = state.get("surface", {}).get("endpoints", [])
    paths = [item.get("path") for item in endpoints if isinstance(item, dict) and item.get("path")]
    if "route_selector" in observations or any("route" in str(x).lower() for x in paths):
        hypotheses.append({"id": "api-route-handler", "claim": "route selector may reach an alternate API handler", "entrypoint": "/fofaapi", "probe": "route/full single-variable comparison", "expected": ["response_schema_diff", "auth_boundary_diff"], "disproof": ["same status and body fingerprint"], "pivots": ["api-reverse", "springboot"], "status": "ready"})
    if "springboot_marker" in observations or "framework_error" in observations:
        hypotheses.append({"id": "same-apex-service", "claim": "same-apex service has a distinct application route surface", "entrypoint": "same-apex:8080/", "probe": "offline error schema and known route comparison", "expected": ["framework_error", "route_difference"], "disproof": ["catch-all redirect on all controlled paths"], "pivots": ["framework-reverse", "api-reverse"], "status": "ready"})
    if "session_storage_token_hint" in observations or "token_storage" in observations:
        hypotheses.append({"id": "client-token-lifecycle", "claim": "client token lifecycle reveals authenticated API state", "entrypoint": "client:sessionStorage", "probe": "map storage read/write sites to endpoint calls", "expected": ["token_lifecycle", "auth_header_usage"], "disproof": ["storage is unused or documentation-only"], "pivots": ["client-reverse", "auth-bypass"], "status": "ready"})
    return hypotheses
