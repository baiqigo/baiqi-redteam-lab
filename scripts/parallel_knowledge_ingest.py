"""Parallel sync + embed for selected knowledge sources, then import Qdrant."""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from opentgtylab_knowledge.runtime_env import ensure_knowledge_env


def process_one(root: Path, source_id: str, batch_size: int, max_records: int) -> dict:
    from opentgtylab_knowledge.embeddings import SiliconFlowEmbeddingClient
    from opentgtylab_knowledge.github_cache import sync_github_source
    from opentgtylab_knowledge.ids import canonical_json
    from opentgtylab_knowledge.parsers import parse_cached_source
    from opentgtylab_knowledge.sources import load_registry

    specs = load_registry(root / "knowledge-sources" / "registry.json")
    spec = next((item for item in specs if item.source_id == source_id), None)
    if spec is None:
        return {"source_id": source_id, "ok": False, "error": "not in registry"}

    source = sync_github_source(spec, root / "data" / "knowledge" / "sources")
    records = parse_cached_source(source)
    if max_records:
        records = records[:max_records]

    output_dir = root / "data" / "knowledge" / "embeddings" / source_id / source.commit
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / "qwen3-embedding-8b.jsonl"
    failures = output_dir / "qwen3-embedding-8b.failures.jsonl"

    completed = set()
    if output.is_file():
        for line in output.read_text(encoding="utf-8").splitlines():
            if line.strip():
                completed.add(json.loads(line)["record_id"])
    pending = [record for record in records if record.record_id not in completed]
    client = SiliconFlowEmbeddingClient()
    written = 0
    failed = 0

    def normalized_text(record):
        return record.content.replace("\x00", " ").strip()[:12000]

    def embed_batch(batch, handle, failure_handle):
        nonlocal written, failed
        try:
            response = client.embed([normalized_text(record) for record in batch])
        except Exception as exc:
            if len(batch) > 1:
                mid = len(batch) // 2
                embed_batch(batch[:mid], handle, failure_handle)
                embed_batch(batch[mid:], handle, failure_handle)
                return
            failure_handle.write(
                canonical_json(
                    {
                        "record_id": batch[0].record_id,
                        "content_sha256": batch[0].content_sha256,
                        "reason": str(exc),
                    }
                )
                + "\n"
            )
            failed += 1
            return
        for record, vector in zip(batch, response.vectors, strict=True):
            handle.write(
                canonical_json(
                    {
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
                    }
                )
                + "\n"
            )
            written += 1
        handle.flush()

    with output.open("a", encoding="utf-8", newline="\n") as handle, failures.open(
        "a", encoding="utf-8", newline="\n"
    ) as failure_handle:
        for start in range(0, len(pending), batch_size):
            embed_batch(pending[start : start + batch_size], handle, failure_handle)

    return {
        "source_id": source_id,
        "ok": True,
        "commit": source.commit,
        "total_records": len(records),
        "already_embedded": len(completed),
        "written": written,
        "failed": failed,
        "output": str(output),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--sources",
        nargs="+",
        required=True,
        help="source_ids to sync+embed in parallel",
    )
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--max-records", type=int, default=0)
    parser.add_argument("--import-qdrant", action="store_true")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    ensure_knowledge_env(root)

    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(process_one, root, source_id, args.batch_size, args.max_records): source_id
            for source_id in args.sources
        }
        for future in as_completed(futures):
            source_id = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                result = {
                    "source_id": source_id,
                    "ok": False,
                    "error": str(exc),
                    "trace": traceback.format_exc(limit=5),
                }
            print(json.dumps(result, ensure_ascii=False), flush=True)
            results.append(result)

    summary = {
        "ok": [item["source_id"] for item in results if item.get("ok")],
        "failed": [item for item in results if not item.get("ok")],
        "written_total": sum(int(item.get("written", 0) or 0) for item in results),
    }
    if args.import_qdrant and any(item.get("ok") for item in results):
        import subprocess

        code = subprocess.call(
            [sys.executable, str(root / "scripts" / "import_qdrant.py"), "--repo-root", str(root)],
            cwd=str(root),
        )
        summary["qdrant_import_exit"] = code

    print(json.dumps({"summary": summary}, ensure_ascii=False, indent=2))
    return 0 if not summary["failed"] else 1


if __name__ == "__main__":
    # Allow `from scripts...` style only if package path exists; process_one uses direct imports.
    raise SystemExit(main())
