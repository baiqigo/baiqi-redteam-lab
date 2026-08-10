"""Bounded local read-only knowledge gateway."""
from __future__ import annotations

from typing import Any

from .case_profile import build_case_profile
from .contracts import QuerySpec
from .graph_projection import neighborhood, project_graph
from .manifest import build_manifest
from .qdrant_search import qdrant_search
from .semantic_search import semantic_search
from .validation import MAX_GRAPH_DEPTH, MAX_QUERY_LENGTH, MAX_RESULTS


class KnowledgeGateway:
    """A local dispatcher; it intentionally has no network or mutation capability."""

    def __init__(self, repo_root, case_dir=None):
        self.repo_root = repo_root
        self.case_dir = case_dir

    def capabilities(self) -> dict[str, Any]:
        return {
            "read_only": True,
            "operations": ["health", "search", "semantic", "recommend", "graph", "evidence", "capabilities"],
            "vendors": {"embedding": "siliconflow-qwen3-embedding-8b", "ragflow": "unavailable", "neo4j": "unavailable"},
        }

    def dispatch(self, spec: QuerySpec) -> dict[str, Any]:
        if spec.operation not in {"health", "search", "semantic", "recommend", "graph", "evidence", "capabilities"}:
            raise ValueError("operation is not allowed")
        if not 0 < spec.limit <= MAX_RESULTS or spec.offset < 0:
            raise ValueError("result limit or offset is invalid")
        if not 0 <= spec.depth <= MAX_GRAPH_DEPTH:
            raise ValueError("graph depth is invalid")
        if len(spec.query) > MAX_QUERY_LENGTH:
            raise ValueError("query exceeds maximum length")
        if spec.operation == "capabilities":
            return {"operation": "capabilities", "capabilities": self.capabilities()}
        if spec.operation == "health":
            return {"operation": "health", "status": "ok", "capabilities": self.capabilities()}
        if spec.operation == "recommend":
            if self.case_dir is None:
                raise ValueError("recommend requires a case")
            profile = build_case_profile(self.case_dir)
            query = spec.query or profile["knowledge_query"]
            try:
                knowledge = qdrant_search(query, limit=spec.limit, repo_root=self.repo_root, with_snippets=True)
                backend = "qdrant"
            except RuntimeError:
                from .embeddings import SiliconFlowEmbeddingClient
                knowledge = semantic_search(query, SiliconFlowEmbeddingClient(), self.repo_root, limit=spec.limit)
                backend = "jsonl_fallback"
            return {
                "operation": "recommend",
                "backend": backend,
                "profile": profile,
                "knowledge": knowledge,
                "note": "External knowledge is reference material; current Case evidence and blockers remain authoritative.",
            }
        if spec.operation == "semantic":
            try:
                results = qdrant_search(spec.query, limit=spec.limit, repo_root=self.repo_root, with_snippets=True)
                backend = "qdrant"
            except RuntimeError:
                from .embeddings import SiliconFlowEmbeddingClient
                results = semantic_search(spec.query, SiliconFlowEmbeddingClient(), self.repo_root, limit=spec.limit)
                backend = "jsonl_fallback"
            return {"operation": "semantic", "backend": backend, "query": spec.query, "results": results}
        manifest = build_manifest(self.repo_root, self.case_dir)
        if spec.operation == "search":
            terms = [term.casefold() for term in spec.query.split() if term.strip()]
            matches = []
            for record in manifest["records"]:
                haystack = " ".join((str(record.get("title", "")), str(record.get("content", "")), " ".join(record.get("signals", [])))).casefold()
                score = sum(term in haystack for term in terms)
                if score:
                    matches.append((score, str(record.get("record_id", "")), record))
            matches.sort(key=lambda item: (-item[0], item[1]))
            selected = [item[2] for item in matches[spec.offset:spec.offset + spec.limit]]
            return {"operation": "search", "total": len(matches), "results": selected, "manifest_sha256": manifest["manifest_sha256"]}
        if spec.operation == "evidence":
            matches = [item for item in manifest["evidence"] if not spec.evidence_id or item.get("evidence_id") == spec.evidence_id]
            if spec.evidence_id and not matches:
                raise KeyError("evidence is not available in this case")
            return {"operation": "evidence", "results": matches[spec.offset:spec.offset + spec.limit], "manifest_sha256": manifest["manifest_sha256"]}
        graph = project_graph(manifest)
        if not spec.node_id:
            return {
                "operation": "graph",
                "summary": graph["summary"],
                "graph_sha256": graph["graph_sha256"],
                "manifest_sha256": manifest["manifest_sha256"],
            }
        context = neighborhood(graph, spec.node_id, spec.depth)
        if len(context["nodes"]) > spec.limit:
            context["nodes"] = context["nodes"][:spec.limit]
            retained = {item["node_id"] for item in context["nodes"]}
            context["edges"] = [
                item for item in context["edges"]
                if item["source"] in retained and item["target"] in retained
            ]
        return {"operation": "graph", "graph": context, "graph_sha256": graph["graph_sha256"]}
