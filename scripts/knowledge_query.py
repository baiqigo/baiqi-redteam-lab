"""CLI for the offline, read-only OpenTgtyLab knowledge projection."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from opentgtylab_knowledge.contracts import QuerySpec
from opentgtylab_knowledge.gateway import KnowledgeGateway
from opentgtylab_knowledge.embeddings import SiliconFlowEmbeddingClient
from opentgtylab_knowledge.github_cache import sync_github_source
from opentgtylab_knowledge.parsers import parse_cached_source
from opentgtylab_knowledge.sources import load_registry
from opentgtylab_knowledge.official_feeds import fetch_json, kev_records, epss_records, save_feed
from opentgtylab_knowledge.graph_projection import project_graph
from opentgtylab_knowledge.ids import canonical_json
from opentgtylab_knowledge.manifest import build_manifest


def _write_derived(path: Path, value: dict, repo_root: Path) -> None:
    path = path.resolve()
    derived_root = (repo_root / "data" / "knowledge").resolve()
    try:
        path.relative_to(derived_root)
    except ValueError as exc:
        raise ValueError("derived output must stay under data/knowledge") from exc
    if path.exists():
        raise FileExistsError("derived output already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_json(value, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--case", type=str, default="")
    parser.add_argument("--output", type=Path)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("manifest")
    subparsers.add_parser("graph")
    sources = subparsers.add_parser("sources")
    source_actions = sources.add_subparsers(dest="source_action", required=True)
    source_actions.add_parser("status")
    source_sync = source_actions.add_parser("sync")
    source_sync.add_argument("source_id")
    source_sync.add_argument("--parse", action="store_true")
    feed = subparsers.add_parser("feed")
    feed.add_argument("source_id", choices=["cisa-kev", "epss"])
    feed.add_argument("--limit", type=int, default=0)
    embed = subparsers.add_parser("embed")
    embed.add_argument("--batch-size", type=int, default=16)
    query = subparsers.add_parser("query")
    query.add_argument("--operation", choices=["health", "search", "semantic", "recommend", "graph", "evidence", "capabilities"], required=True)
    query.add_argument("--query", default="")
    query.add_argument("--node-id", default="")
    query.add_argument("--evidence-id", default="")
    query.add_argument("--limit", type=int, default=10)
    query.add_argument("--offset", type=int, default=0)
    query.add_argument("--depth", type=int, default=1)
    args = parser.parse_args()
    try:
        repo_root = args.repo_root.resolve()
        cases_root = (repo_root / "cases").resolve()
        case_dir = None
        if args.case:
            case_dir = (cases_root / args.case).resolve()
            try:
                case_dir.relative_to(cases_root)
            except ValueError as exc:
                raise ValueError("case path escapes the cases directory") from exc
        if case_dir and not case_dir.is_dir():
            raise FileNotFoundError(f"case not found: {args.case}")
        if args.command == "manifest":
            result = build_manifest(repo_root, case_dir)
        elif args.command == "graph":
            result = project_graph(build_manifest(repo_root, case_dir))
        elif args.command == "sources":
            specs = load_registry(repo_root / "knowledge-sources" / "registry.json")
            if args.source_action == "status":
                result = {
                    "sources": [{
                        "source_id": spec.source_id,
                        "repository": spec.repository,
                        "ref": spec.ref,
                        "mode": spec.mode,
                        "parser": spec.parser,
                        "categories": spec.categories,
                        "cached": any((repo_root / "data" / "knowledge" / "sources" / spec.source_id).glob("*/source.json")),
                    } for spec in specs]
                }
            else:
                spec = next((item for item in specs if item.source_id == args.source_id), None)
                if spec is None:
                    raise KeyError("source ID is not registered")
                source = sync_github_source(spec, repo_root / "data" / "knowledge" / "sources")
                records = parse_cached_source(source) if args.parse else ()
                result = {
                    "source_id": spec.source_id,
                    "repository": spec.repository,
                    "commit": source.commit,
                    "files": len(source.files),
                    "records": len(records),
                    "mode": spec.mode,
                    "parser": spec.parser,
                }
        elif args.command == "feed":
            payload, metadata = fetch_json(args.source_id)
            records = kev_records(payload, metadata) if args.source_id == "cisa-kev" else epss_records(payload, metadata)
            if args.limit:
                records = records[:args.limit]
            snapshot = save_feed(repo_root, args.source_id, payload, metadata)
            result = {"source_id": args.source_id, "records": len(records), "snapshot": str(snapshot), "sha256": metadata["sha256"]}
        elif args.command == "embed":
            if args.output is None:
                raise ValueError("embed requires --output under data/knowledge")
            if args.batch_size <= 0 or args.batch_size > 64:
                raise ValueError("batch size must be between 1 and 64")
            manifest = build_manifest(repo_root, case_dir)
            client = SiliconFlowEmbeddingClient()
            vectors = []
            records = manifest["records"]
            for start in range(0, len(records), args.batch_size):
                batch = records[start:start + args.batch_size]
                response = client.embed([record["content"] for record in batch])
                vectors.extend({
                    "record_id": record["record_id"],
                    "content_sha256": record["content_sha256"],
                    "embedding": list(vector),
                } for record, vector in zip(batch, response.vectors, strict=True))
            result = {
                "schema_version": "1.0",
                "contract": "knowledge-embeddings-v1",
                "provider": "siliconflow",
                "model": client.model,
                "dimensions": len(vectors[0]["embedding"]) if vectors else 0,
                "manifest_sha256": manifest["manifest_sha256"],
                "vectors": vectors,
            }
        else:
            result = KnowledgeGateway(repo_root, case_dir).dispatch(QuerySpec(
                operation=args.operation, query=args.query, case_slug=args.case,
                node_id=args.node_id, evidence_id=args.evidence_id, limit=args.limit,
                offset=args.offset, depth=args.depth,
            ))
        if args.output:
            _write_derived(args.output, result, repo_root)
        if args.command == "embed":
            print(canonical_json({
                "contract": result["contract"],
                "model": result["model"],
                "dimensions": result["dimensions"],
                "vectors_written": len(result["vectors"]),
                "output": str(args.output),
            }, indent=2))
        else:
            print(canonical_json(result, indent=2))
        return 0
    except (FileNotFoundError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(f"knowledge-query: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
