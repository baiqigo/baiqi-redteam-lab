"""Local semantic retrieval over persisted external embedding artifacts."""
from __future__ import annotations

import json
from pathlib import Path

from .embedding_artifact import cosine_similarity
from .embeddings import SiliconFlowEmbeddingClient


def load_embedding_records(root: Path, source_ids: tuple[str, ...] = ()) -> tuple[dict, ...]:
    base = root / "data" / "knowledge" / "embeddings"
    records = []
    for path in sorted(base.glob("**/qwen3-embedding-8b.jsonl")):
        if source_ids and path.parents[1].name not in source_ids:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
    return tuple(records)


def semantic_search(
    query: str,
    client: SiliconFlowEmbeddingClient,
    root: Path,
    limit: int = 10,
    source_ids: tuple[str, ...] = (),
) -> list[dict]:
    if not query.strip():
        raise ValueError("semantic query is required")
    if not 0 < limit <= 100:
        raise ValueError("semantic result limit is invalid")
    query_vector = list(client.embed([query]).vectors[0])
    matches = []
    for record in load_embedding_records(root, source_ids):
        vector = record.get("embedding", [])
        if len(vector) != len(query_vector):
            continue
        score = cosine_similarity(query_vector, vector)
        matches.append((score, record))
    matches.sort(key=lambda item: (-item[0], item[1].get("record_id", "")))
    return [{
        "score": round(score, 6),
        "record_id": record.get("record_id", ""),
        "source_id": record.get("source_id", ""),
        "source_commit": record.get("source_commit", ""),
        "source_path": record.get("source_path", ""),
        "kind": record.get("kind", ""),
        "title": record.get("title", ""),
        "metadata": record.get("metadata", {}),
    } for score, record in matches[:limit]]
