"""MCP facade for the persistent OpenTgtyLab knowledge database."""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mcp.server.fastmcp import FastMCP

from opentgtylab_knowledge.attack_graph_store import load_attack_graph, search_attack_chains
from opentgtylab_knowledge.case_profile import build_case_profile
from opentgtylab_knowledge.qdrant_search import qdrant_search
from opentgtylab_knowledge.runtime_env import ensure_knowledge_env, knowledge_env_status

ROOT = Path(os.environ.get("OPEN_TGTYLAB_ROOT", Path(__file__).resolve().parents[1])).resolve()
# Load deploy/knowledge.env before any tool runs so semantic search has a key.
ensure_knowledge_env(ROOT)
mcp = FastMCP("knowledge_database")


@mcp.tool()
def knowledge_health() -> dict:
    """Report local Qdrant/Neo4j knowledge database configuration and availability."""
    ensure_knowledge_env(ROOT)
    status = knowledge_env_status()
    qdrant = "unavailable"
    points = None
    try:
        with urllib.request.urlopen("http://127.0.0.1:6333/healthz", timeout=5) as response:
            qdrant = response.read().decode()
        with urllib.request.urlopen(
            "http://127.0.0.1:6333/collections/security_knowledge_qwen3_8b", timeout=5
        ) as response:
            payload = json.loads(response.read().decode())
            points = payload.get("result", {}).get("points_count")
    except Exception:
        pass
    return {
        "root": str(ROOT),
        "qdrant": qdrant,
        "qdrant_points": points,
        "embedding_model": status["embedding_model"],
        "embedding_endpoint": status["embedding_endpoint"],
        "embedding_key_configured": status["embedding_key_configured"],
        "env_files_loaded": status["env_files_loaded"],
        "vectors_dir": str(ROOT / "data" / "knowledge" / "embeddings"),
        "role": "External reference retrieval only. The model owns attack decisions after recon.",
        "note": (
            "If embedding_key_configured is false, put the SiliconFlow key in "
            "deploy/knowledge.env (gitignored) and restart the knowledge_database MCP."
        ),
    }


@mcp.tool()
def knowledge_search(query: str, limit: int = 8) -> list[dict]:
    """Search persistent external vulnerability knowledge by semantic similarity.

    Returns provenance, metadata, and a short local snippet when the source is
    cached. This is reference material for the model — not an attack decision.
    """
    ensure_knowledge_env(ROOT)
    return qdrant_search(query, limit=limit, repo_root=ROOT, with_snippets=True)


@mcp.tool()
def knowledge_recommend(case_slug: str, limit: int = 8) -> dict:
    """Build a Case Profile from recon observations/surface and retrieve related external knowledge.

    Intended use after asset mapping / surface modeling: feed stacks, signals,
    endpoints, and interesting parameters into semantic search. Results are
    external references (cheat sheets, payloads, nuclei templates, WAF markers).
    Skills and the model still own prioritization, tool choice, and verification.
    """
    ensure_knowledge_env(ROOT)
    case_dir = (ROOT / "cases" / case_slug).resolve()
    try:
        case_dir.relative_to((ROOT / "cases").resolve())
    except ValueError as exc:
        raise ValueError("case slug escapes cases directory") from exc
    if not case_dir.is_dir():
        raise ValueError("case not found")
    profile = build_case_profile(case_dir)
    query = profile.get("knowledge_query") or ""
    knowledge = qdrant_search(query, limit=limit, repo_root=ROOT, with_snippets=True) if query.strip() else []
    return {
        "profile": profile,
        "knowledge": knowledge,
        "note": (
            "Database output is external reference context only. "
            "Use Skills/Hunter for validation; the model decides next actions from current Case evidence."
        ),
    }


@mcp.tool()
def knowledge_chain_search(
    seed_ids: list[str],
    goal_kinds: list[str],
    observed_ids: list[str] | None = None,
    max_hops: int = 4,
    limit: int = 8,
) -> list[dict]:
    """Retrieve bounded multi-hop attack chains from explicit graph entities.

    Returns prerequisite gaps, blockers, evidence-bearing relations, and scores.
    Seed IDs normally come from Case observations or semantic entity matches.
    """
    if not seed_ids or not goal_kinds:
        raise ValueError("seed_ids and goal_kinds are required")
    return search_attack_chains(
        ROOT,
        set(seed_ids),
        set(goal_kinds),
        observed_ids=set(observed_ids or seed_ids),
        max_hops=max_hops,
        limit=limit,
    )


@mcp.tool()
def knowledge_graph_neighborhood(node_id: str, depth: int = 2) -> dict:
    """Return a bounded directed neighborhood from the persistent attack graph."""
    if not 0 <= depth <= 4:
        raise ValueError("depth must be between 0 and 4")
    graph = load_attack_graph(ROOT)
    nodes = {item.node_id: item for item in graph.nodes}
    if node_id not in nodes:
        raise ValueError("attack graph node not found")
    seen = {node_id}
    frontier = {node_id}
    for _ in range(depth):
        next_frontier = set()
        for edge in graph.edges:
            if edge.source in frontier and edge.target not in seen:
                next_frontier.add(edge.target)
        seen.update(next_frontier)
        frontier = next_frontier
    return {
        "nodes": [item.__dict__ for item in graph.nodes if item.node_id in seen],
        "edges": [item.__dict__ for item in graph.edges if item.source in seen and item.target in seen],
    }


if __name__ == "__main__":
    mcp.run()
