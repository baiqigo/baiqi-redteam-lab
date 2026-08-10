"""Stable chunking and embedding artifacts for external knowledge records."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from .contracts import KnowledgeRecord
from .embeddings import SiliconFlowEmbeddingClient
from .ids import canonical_json, sha256_bytes, stable_id


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_id: str
    record_id: str
    ordinal: int
    text: str
    content_sha256: str
    metadata: dict


def chunk_record(record: KnowledgeRecord, max_chars: int = 2400) -> tuple[KnowledgeChunk, ...]:
    if max_chars < 256:
        raise ValueError("chunk size must be at least 256 characters")
    paragraphs = [part.strip() for part in record.content.split("\n\n") if part.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs or [record.content]:
        if current and len(current) + len(paragraph) + 2 > max_chars:
            chunks.append(current)
            current = ""
        while len(paragraph) > max_chars:
            cut = paragraph.rfind("\n", 0, max_chars)
            cut = cut if cut > max_chars // 2 else max_chars
            chunks.append(paragraph[:cut].strip())
            paragraph = paragraph[cut:].strip()
        current = paragraph if not current else current + "\n\n" + paragraph
    if current:
        chunks.append(current)
    return tuple(
        KnowledgeChunk(
            chunk_id=stable_id("chunk", {"record_id": record.record_id, "ordinal": index, "text": text}),
            record_id=record.record_id,
            ordinal=index,
            text=text,
            content_sha256=sha256_bytes(text.encode("utf-8")),
            metadata={"kind": record.kind, "title": record.title, "source": record.provenance.source_ref, **record.metadata},
        )
        for index, text in enumerate(chunks)
    )


def build_embedding_artifact(
    records: Iterable[KnowledgeRecord],
    client: SiliconFlowEmbeddingClient,
    batch_size: int = 16,
) -> dict:
    if not 0 < batch_size <= 64:
        raise ValueError("batch size must be between 1 and 64")
    chunks = tuple(chunk for record in records for chunk in chunk_record(record))
    vectors = []
    dimensions = 0
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        response = client.embed([chunk.text for chunk in batch])
        dimensions = response.dimensions
        vectors.extend({
            "chunk_id": chunk.chunk_id,
            "record_id": chunk.record_id,
            "ordinal": chunk.ordinal,
            "content_sha256": chunk.content_sha256,
            "metadata": chunk.metadata,
            "embedding": list(vector),
        } for chunk, vector in zip(batch, response.vectors, strict=True))
    artifact = {
        "schema_version": "1.0",
        "contract": "knowledge-embeddings-v1",
        "model": client.model,
        "dimensions": dimensions,
        "chunks": vectors,
    }
    artifact["artifact_sha256"] = sha256_bytes(canonical_json(artifact).encode("utf-8"))
    return artifact


def cosine_similarity(left: list[float], right: list[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    return numerator / (left_norm * right_norm) if left_norm and right_norm else 0.0
