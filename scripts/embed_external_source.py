"""Resumable external-source embedding batch runner."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from opentgtylab_knowledge.embeddings import SiliconFlowEmbeddingClient
from opentgtylab_knowledge.github_cache import sync_github_source
from opentgtylab_knowledge.ids import canonical_json
from opentgtylab_knowledge.parsers import parse_cached_source
from opentgtylab_knowledge.sources import load_registry


def load_completed(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    return {
        json.loads(line)["record_id"]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_id")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--max-records", type=int, default=0)
    args = parser.parse_args()
    if not 0 < args.batch_size <= 64:
        raise SystemExit("batch size must be between 1 and 64")
    root = args.repo_root.resolve()
    specs = load_registry(root / "knowledge-sources" / "registry.json")
    spec = next((item for item in specs if item.source_id == args.source_id), None)
    if spec is None:
        raise SystemExit("source ID is not registered")
    source = sync_github_source(spec, root / "data" / "knowledge" / "sources")
    records = parse_cached_source(source)
    if args.max_records:
        records = records[:args.max_records]
    output_dir = root / "data" / "knowledge" / "embeddings" / args.source_id / source.commit
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / "qwen3-embedding-8b.jsonl"
    failures = output_dir / "qwen3-embedding-8b.failures.jsonl"
    completed = load_completed(output)
    pending = [record for record in records if record.record_id not in completed]
    client = SiliconFlowEmbeddingClient()
    written = 0
    failed = 0

    def normalized_text(record):
        text = record.content.replace("\x00", " ").strip()
        return text[:12000]

    def embed_batch(batch, handle, failure_handle):
        nonlocal written, failed
        try:
            response = client.embed([normalized_text(record) for record in batch])
        except Exception as exc:
            if len(batch) > 1:
                midpoint = len(batch) // 2
                embed_batch(batch[:midpoint], handle, failure_handle)
                embed_batch(batch[midpoint:], handle, failure_handle)
                return
            failure_handle.write(canonical_json({
                "record_id": batch[0].record_id,
                "content_sha256": batch[0].content_sha256,
                "reason": str(exc),
            }) + "\n")
            failed += 1
            return
        for record, vector in zip(batch, response.vectors, strict=True):
            handle.write(canonical_json({
                "record_id": record.record_id,
                "content_sha256": record.content_sha256,
                "source_id": spec.source_id,
                "source_commit": source.commit,
                "source_path": record.source_path,
                "kind": record.kind,
                "title": record.title,
                "metadata": record.metadata,
                "model": response.model,
                "dimensions": response.dimensions,
                "embedding": list(vector),
            }) + "\n")
            written += 1
        handle.flush()

    with output.open("a", encoding="utf-8", newline="\n") as handle, failures.open("a", encoding="utf-8", newline="\n") as failure_handle:
        for start in range(0, len(pending), args.batch_size):
            embed_batch(pending[start:start + args.batch_size], handle, failure_handle)
    print(canonical_json({
        "source_id": spec.source_id,
        "commit": source.commit,
        "total_records": len(records),
        "already_embedded": len(completed),
        "written": written,
        "failed": failed,
        "failures": str(failures),
        "output": str(output),
        "model": client.model,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
