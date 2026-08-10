"""Import external knowledge records and relations into Neo4j."""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from opentgtylab_knowledge.github_cache import sync_github_source
from opentgtylab_knowledge.parsers import parse_cached_source
from opentgtylab_knowledge.sources import load_registry


def cypher(url: str, user: str, password: str, statement: str, parameters: dict | None = None) -> None:
    auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    body = json.dumps({"statements": [{"statement": statement, "parameters": parameters or {}}]}).encode()
    req = urllib.request.Request(f"{url}/db/neo4j/tx/commit", data=body, method="POST", headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            payload = json.loads(response.read().decode())
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Neo4j request failed") from exc
    if payload.get("errors"):
        raise RuntimeError(f"Neo4j rejected statement: {payload['errors'][0].get('message', 'unknown')}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_id")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--url", default=os.environ.get("KNOWLEDGE_NEO4J_URL", "http://127.0.0.1:7474"))
    parser.add_argument("--user", default="neo4j")
    parser.add_argument("--password", default=os.environ.get("KNOWLEDGE_NEO4J_PASSWORD", ""))
    parser.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args()
    if not args.password:
        raise SystemExit("KNOWLEDGE_NEO4J_PASSWORD is required")
    root = args.repo_root.resolve()
    spec = next((item for item in load_registry(root / "knowledge-sources" / "registry.json") if item.source_id == args.source_id), None)
    if spec is None:
        raise SystemExit("source ID is not registered")
    source = sync_github_source(spec, root / "data" / "knowledge" / "sources")
    records = parse_cached_source(source)
    cypher(args.url, args.user, args.password, "CREATE CONSTRAINT knowledge_record_id IF NOT EXISTS FOR (n:KnowledgeRecord) REQUIRE n.id IS UNIQUE")
    cypher(args.url, args.user, args.password, "CREATE CONSTRAINT knowledge_source_id IF NOT EXISTS FOR (n:KnowledgeSource) REQUIRE n.id IS UNIQUE")
    cypher(args.url, args.user, args.password, "CREATE CONSTRAINT knowledge_cve_id IF NOT EXISTS FOR (n:CVE) REQUIRE n.id IS UNIQUE")
    cypher(args.url, args.user, args.password, "MERGE (s:KnowledgeSource {id:$id}) SET s.repository=$repository,s.commit=$commit,s.license=$license,s.mode=$mode", {"id": spec.source_id, "repository": spec.repository, "commit": source.commit, "license": spec.license, "mode": spec.mode})
    imported = 0
    for start in range(0, len(records), args.batch_size):
        rows = []
        for record in records[start:start + args.batch_size]:
            rows.append({"id": record.record_id, "kind": record.kind, "title": record.title, "path": record.source_path, "url": record.provenance.source_ref, "sha256": record.content_sha256, "cves": record.metadata.get("cves", []), "waf_vendor": record.metadata.get("waf_vendor", ""), "template_id": record.metadata.get("template_id", "")})
        cypher(args.url, args.user, args.password, "UNWIND $rows AS row MERGE (r:KnowledgeRecord {id:row.id}) SET r.kind=row.kind,r.title=row.title,r.path=row.path,r.url=row.url,r.sha256=row.sha256 WITH r,row MATCH (s:KnowledgeSource {id:$source}) MERGE (s)-[:CONTAINS]->(r) FOREACH (cve IN row.cves | MERGE (c:CVE {id:cve}) MERGE (r)-[:REFERENCES_CVE]->(c)) FOREACH (_ IN CASE WHEN row.waf_vendor <> '' THEN [1] ELSE [] END | MERGE (w:WAF {name:row.waf_vendor}) MERGE (r)-[:DESCRIBES_WAF]->(w)) FOREACH (_ IN CASE WHEN row.template_id <> '' THEN [1] ELSE [] END | MERGE (t:Template {id:row.template_id}) MERGE (r)-[:IS_TEMPLATE]->(t))", {"rows": rows, "source": spec.source_id})
        imported += len(rows)
    print(json.dumps({"source_id": spec.source_id, "commit": source.commit, "records": imported, "url": args.url}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
