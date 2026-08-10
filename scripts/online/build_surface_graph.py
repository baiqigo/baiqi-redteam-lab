"""Build a compact endpoint graph from a case state and saved observations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


from case_loader import normalize_case


def build_graph(state: dict[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    state = normalize_case(state, base_dir)
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []

    def node(key: str, kind: str, **fields: Any) -> None:
        item = nodes.setdefault(key, {"id": key, "kind": kind, "evidence": []})
        item.update({k: v for k, v in fields.items() if v is not None})

    surface = state.get("surface", {})
    inventory = surface.get("inventory", {})
    data = inventory if isinstance(inventory, dict) else {}
    endpoints = surface.get("endpoints", [])
    for endpoint in endpoints:
        path = endpoint.get("path") if isinstance(endpoint, dict) else None
        if not path:
            continue
        endpoint_id = f"endpoint:{path}"
        node(endpoint_id, "endpoint", path=path, method=endpoint.get("method", "GET"), confidence=endpoint.get("confidence"))
        node("client:html", "client", source="first_party_html")
        edges.append({"from": "client:html", "to": endpoint_id, "kind": "calls", "evidence": "js_api_inventory"})
        params = endpoint.get("parameters", [])
        if isinstance(params, str):
            params = [p.strip() for p in params.split(",") if p.strip()]
        for param in params or []:
            param_id = f"parameter:{path}:{param}"
            node(param_id, "parameter", name=param, endpoint=path)
            edges.append({"from": endpoint_id, "to": param_id, "kind": "accepts", "evidence": "js_api_inventory"})
    for storage in data.get("token_storage", []) or surface.get("token_storage", []):
        storage_id = f"storage:{storage}"
        node(storage_id, "client_storage", name=storage)
        for endpoint in endpoints:
            path = endpoint.get("path") if isinstance(endpoint, dict) else None
            if path:
                edges.append({"from": storage_id, "to": f"endpoint:{path}", "kind": "auth_hint", "evidence": "token_storage"})
    for observation in state.get("observations", []):
        if isinstance(observation, str):
            if "springboot" in observation.lower():
                node("service:springboot", "service", framework="springboot")
            if "rate_limit" in observation or "429" in observation:
                node("edge:rate-limit", "response_class", response_class="rate_limit")
    return {"nodes": list(nodes.values()), "edges": edges, "summary": {"endpoint_count": len([n for n in nodes.values() if n["kind"] == "endpoint"]), "node_count": len(nodes), "edge_count": len(edges)}}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    state = json.loads(args.state.read_text(encoding="utf-8"))
    graph = build_graph(state, args.state.parent.parent.parent)
    text = json.dumps(graph, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
