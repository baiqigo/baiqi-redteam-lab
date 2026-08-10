"""Qdrant-backed semantic retrieval for the persistent knowledge database."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from .embeddings import SiliconFlowEmbeddingClient
from .snippet_resolve import attach_snippets


def qdrant_search(
    query: str,
    limit: int = 10,
    url: str | None = None,
    collection: str = "security_knowledge_qwen3_8b",
    repo_root: Path | str | None = None,
    with_snippets: bool = True,
) -> list[dict]:
    if not query.strip():
        raise ValueError("semantic query is required")
    if not 0 < limit <= 100:
        raise ValueError("semantic result limit is invalid")
    base = url or os.environ.get("KNOWLEDGE_QDRANT_URL", "http://127.0.0.1:6333")
    vector = list(SiliconFlowEmbeddingClient().embed([query]).vectors[0])
    body = json.dumps({"query": vector, "limit": limit, "with_payload": True}).encode()
    request = urllib.request.Request(
        f"{base}/collections/{collection}/points/query",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode())
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Qdrant semantic search failed") from exc
    results = payload.get("result", {}).get("points", payload.get("result", []))
    rows = [{"score": round(float(item.get("score", 0)), 6), **item.get("payload", {})} for item in results]
    if with_snippets:
        root = Path(repo_root or os.environ.get("OPEN_TGTYLAB_ROOT", Path.cwd())).resolve()
        rows = attach_snippets(rows, root)
    return rows
