"""Read-only database readiness and Case recommendation validation."""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from opentgtylab_knowledge.case_profile import build_case_profile
from opentgtylab_knowledge.embeddings import SiliconFlowEmbeddingClient
from opentgtylab_knowledge.qdrant_search import qdrant_search


def neo4j_count(password: str) -> dict:
    auth = base64.b64encode(f"neo4j:{password}".encode()).decode()
    body = json.dumps({"statements":[{"statement":"MATCH (n) RETURN count(n) AS nodes UNION ALL MATCH ()-[r]->() RETURN count(r) AS nodes"}]}).encode()
    request = urllib.request.Request("http://127.0.0.1:7474/db/neo4j/tx/commit", data=body, method="POST", headers={"Authorization":f"Basic {auth}","Content-Type":"application/json"})
    with urllib.request.urlopen(request,timeout=30) as response:
        data=json.loads(response.read().decode())
    rows=[item["row"][0] for item in data["results"][0]["data"]]
    return {"nodes":rows[0],"relations":rows[1]}


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_slug")
    parser.add_argument("--repo-root",type=Path,default=Path.cwd())
    parser.add_argument("--limit",type=int,default=5)
    args=parser.parse_args()
    root=args.repo_root.resolve()
    case=root/"cases"/args.case_slug
    if not case.is_dir(): raise SystemExit("case not found")
    profile=build_case_profile(case)
    results=qdrant_search(profile["knowledge_query"],limit=args.limit)
    password=os.environ.get("KNOWLEDGE_NEO4J_PASSWORD","")
    graph=neo4j_count(password) if password else {"nodes":None,"relations":None}
    print(json.dumps({"case":args.case_slug,"profile":profile,"recommendations":results,"database":graph},ensure_ascii=False,indent=2))
    return 0

if __name__=="__main__": raise SystemExit(main())
