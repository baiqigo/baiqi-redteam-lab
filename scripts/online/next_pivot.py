"""Rank evidence-backed online entry points and propose the next pivot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from case_loader import normalize_case


def rank_entrypoints(state: dict[str, Any], base_dir=None) -> list[dict[str, Any]]:
    state = normalize_case(state, base_dir)
    surface = state.get("surface", {})
    endpoints = surface.get("endpoints", [])
    blocked = "rate_limit_observed" in state.get("capabilities", []) or any("rate_limit" in str(x) or "429" in str(x) for x in state.get("observations", []))
    ranked = []
    for endpoint in endpoints:
        if not isinstance(endpoint, dict) or not endpoint.get("path"):
            continue
        path = endpoint["path"]
        score = 50
        reasons = ["first_party_endpoint", "confirmed_from_client_surface"]
        if endpoint.get("parameters"):
            score += 15
            reasons.append("controllable_parameters")
        if endpoint.get("auth_hint"):
            score += 10
            reasons.append("auth_boundary_visible")
        if "validate" in path or "announcements" in path:
            score += 5
            reasons.append("low_side_effect_entrypoint")
        if blocked:
            score -= 12
            reasons.append("rate_limit_context_requires_spacing")
        ranked.append({"entrypoint": path, "method": endpoint.get("method", "GET"), "score": score, "reasons": reasons, "next": "schema_reverse_then_single_variable_probe"})
    if any("springboot" in str(x).lower() for x in state.get("observations", [])):
        ranked.append({"entrypoint": "same-apex:8080/", "method": "GET", "score": 64, "reasons": ["springboot_marker", "service_difference", "management_port_candidate"], "next": "framework_route_and_error_schema_reverse"})
    return sorted(ranked, key=lambda item: (-item["score"], item["entrypoint"]))


def next_pivot(state: dict[str, Any], base_dir=None) -> dict[str, Any]:
    state = normalize_case(state, base_dir)
    ranked = rank_entrypoints(state, base_dir)
    blocked = [str(x) for x in state.get("blockers", [])]
    if any("rate" in item.lower() or "429" in item for item in blocked):
        action = "PIVOT"
        reason = "rate-limit blocker makes repeated parameter matrix low-information"
    else:
        action = "DEEPEN"
        reason = "confirmed first-party surface has controllable API parameters"
    return {"action": action, "reason": reason, "entrypoints": ranked[:3], "fallbacks": ["client_reverse", "api_schema_reverse", "same_apex_service_diff"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    state = json.loads(args.state.read_text(encoding="utf-8"))
    result = next_pivot(state, args.state.parent.parent.parent)
    if args.format == "markdown":
        print(f"# Next action: {result['action']}\n\n{result['reason']}\n")
        for item in result["entrypoints"]:
            print(f"- `{item['entrypoint']}` score={item['score']}: {item['next']} ({', '.join(item['reasons'])})")
        print("\nFallbacks: " + ", ".join(result["fallbacks"]))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
