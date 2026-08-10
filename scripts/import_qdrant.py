"""Import persisted embedding JSONL artifacts into Qdrant."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from opentgtylab_knowledge.ids import canonical_json, sha256_bytes


def request(url: str, method: str = "GET", body: dict | None = None) -> dict:
    data = canonical_json(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore") if exc.fp else ""
        raise RuntimeError(f"Qdrant request failed: {method} {url} ({exc.code}) {detail[:300]}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Qdrant request failed: {method} {url}") from exc


def point_id(record_id: str) -> int:
    return int(hashlib.sha256(record_id.encode("utf-8")).hexdigest()[:15], 16)


def records(root: Path):
    for path in sorted((root / "data" / "knowledge" / "embeddings").glob("**/qwen3-embedding-8b.jsonl")):
        # Skip empty placeholder files
        if path.stat().st_size == 0:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                yield json.loads(line)


def ensure_collection(url: str, collection: str, dimensions: int) -> None:
    try:
        info = request(f"{url}/collections/{collection}")
        existing = info.get("result", {}).get("config", {}).get("params", {}).get("vectors", {})
        size = existing.get("size") if isinstance(existing, dict) else None
        if size and int(size) != dimensions:
            raise RuntimeError(f"collection dimension mismatch: have {size}, need {dimensions}")
        return
    except RuntimeError as exc:
        if "(404)" not in str(exc):
            # Collection exists or other error — only create on 404.
            if "404" not in str(exc):
                # Try create only if missing; 409 means already there.
                pass
    try:
        request(
            f"{url}/collections/{collection}",
            "PUT",
            {"vectors": {"size": dimensions, "distance": "Cosine"}},
        )
    except RuntimeError as exc:
        if "409" in str(exc) or "already" in str(exc).lower():
            return
        # If collection exists, GET should work; otherwise re-raise.
        try:
            request(f"{url}/collections/{collection}")
            return
        except RuntimeError:
            raise exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--url", default=os.environ.get("KNOWLEDGE_QDRANT_URL", "http://127.0.0.1:6333"))
    parser.add_argument("--collection", default="security_knowledge_qwen3_8b")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument(
        "--sources",
        nargs="*",
        default=None,
        help="Optional source_id filter; default imports all embedding JSONL files",
    )
    args = parser.parse_args()
    root = args.repo_root.resolve()
    items = list(records(root))
    if args.sources:
        wanted = set(args.sources)
        items = [item for item in items if item.get("source_id") in wanted]
    if not items:
        raise SystemExit("no embedding artifacts found")
    dimensions = len(items[0]["embedding"])
    ensure_collection(args.url, args.collection, dimensions)
    uploaded = 0
    for start in range(0, len(items), args.batch_size):
        batch = items[start : start + args.batch_size]
        points = []
        for item in batch:
            if not item.get("embedding"):
                continue
            payload = {
                key: item.get(key)
                for key in (
                    "record_id",
                    "content_sha256",
                    "source_id",
                    "source_commit",
                    "source_path",
                    "kind",
                    "title",
                    "metadata",
                    "model",
                    "dimensions",
                )
            }
            points.append({"id": point_id(item["record_id"]), "vector": item["embedding"], "payload": payload})
        if not points:
            continue
        request(f"{args.url}/collections/{args.collection}/points?wait=true", "PUT", {"points": points})
        uploaded += len(points)
        if uploaded % 1024 == 0 or start == 0:
            print(json.dumps({"uploaded": uploaded, "total": len(items)}, ensure_ascii=False), flush=True)
    manifest = {
        "collection": args.collection,
        "url": args.url,
        "model": items[0].get("model"),
        "dimensions": dimensions,
        "points": uploaded,
        "artifact_sha256": sha256_bytes(
            canonical_json(
                [
                    {key: item.get(key) for key in ("record_id", "content_sha256", "source_id", "source_commit")}
                    for item in items
                ]
            ).encode("utf-8")
        ),
    }
    output = root / "data" / "knowledge" / "qdrant-index.json"
    output.write_text(canonical_json(manifest, indent=2) + "\n", encoding="utf-8")
    print(canonical_json(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
