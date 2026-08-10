"""Import official KEV and EPSS records into Neo4j."""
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

from opentgtylab_knowledge.official_feeds import epss_records, fetch_json, kev_records, save_feed


def commit(url: str, password: str, statement: str, parameters: dict) -> None:
    auth = base64.b64encode(f"neo4j:{password}".encode()).decode()
    req = urllib.request.Request(f"{url}/db/neo4j/tx/commit", data=json.dumps({"statements":[{"statement":statement,"parameters":parameters}]}).encode(), method="POST", headers={"Authorization":f"Basic {auth}","Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            payload=json.loads(response.read().decode())
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Neo4j official feed import failed") from exc
    if payload.get("errors"):
        raise RuntimeError(payload["errors"][0].get("message","Neo4j error"))


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feed", choices=["cisa-kev","epss"])
    parser.add_argument("--repo-root",type=Path,default=Path.cwd())
    parser.add_argument("--url",default="http://127.0.0.1:7474")
    parser.add_argument("--password",default=os.environ.get("KNOWLEDGE_NEO4J_PASSWORD",""))
    parser.add_argument("--limit",type=int,default=0)
    args=parser.parse_args()
    if not args.password: raise SystemExit("KNOWLEDGE_NEO4J_PASSWORD is required")
    payload,meta=fetch_json(args.feed)
    save_feed(args.repo_root.resolve(),args.feed,payload,meta)
    records=kev_records(payload,meta) if args.feed=="cisa-kev" else epss_records(payload,meta)
    if args.limit: records=records[:args.limit]
    if args.feed=="cisa-kev":
        commit(args.url,args.password,"CREATE CONSTRAINT kev_id IF NOT EXISTS FOR (n:KEVRecord) REQUIRE n.id IS UNIQUE",{})
        rows=[{"id":r.record_id,"cve":r.metadata["cve"],"title":r.title,"due":r.metadata.get("due_date","") ,"action":r.metadata.get("required_action","")} for r in records]
        statement="UNWIND $rows AS row MERGE (k:KEVRecord {id:row.id}) SET k.title=row.title,k.due_date=row.due,k.required_action=row.action MERGE (c:CVE {id:row.cve}) MERGE (c)-[:IN_KEV]->(k)"
    else:
        commit(args.url,args.password,"CREATE CONSTRAINT epss_id IF NOT EXISTS FOR (n:EPSSScore) REQUIRE n.id IS UNIQUE",{})
        rows=[{"id":r.record_id,"cve":r.metadata["cve"],"score":r.metadata.get("epss",""),"percentile":r.metadata.get("percentile","") ,"date":r.metadata.get("date","")} for r in records]
        statement="UNWIND $rows AS row MERGE (e:EPSSScore {id:row.id}) SET e.score=row.score,e.percentile=row.percentile,e.date=row.date MERGE (c:CVE {id:row.cve}) MERGE (c)-[:HAS_EPSS]->(e)"
    for start in range(0,len(rows),500): commit(args.url,args.password,statement,{"rows":rows[start:start+500]})
    print(json.dumps({"feed":args.feed,"records":len(records),"url":args.url},ensure_ascii=False))
    return 0

if __name__=="__main__": raise SystemExit(main())
