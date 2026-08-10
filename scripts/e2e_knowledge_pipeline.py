"""End-to-end knowledge database pipeline test.

Stages:
  1. unit tests
  2. runtime env + Qdrant health
  3. registry/cache/embedding coverage
  4. semantic search smoke (known high-signal queries)
  5. post-recon case profile + recommend
  6. gateway operations
  7. snippet attachment

Exit 0 only if all hard gates pass. Soft warnings are reported but do not fail.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from opentgtylab_knowledge.case_profile import build_case_profile
from opentgtylab_knowledge.contracts import QuerySpec
from opentgtylab_knowledge.gateway import KnowledgeGateway
from opentgtylab_knowledge.qdrant_search import qdrant_search
from opentgtylab_knowledge.runtime_env import ensure_knowledge_env, knowledge_env_status
from opentgtylab_knowledge.sources import load_registry


EXPECTED_ACTIVE = {
    "owasp-cheat-sheets",
    "payloads-all-the-things",
    "nuclei-templates",
    "wafw00f-signatures",
    "vulnerability-wiki-poc",
    "secknowledge",
    "owasp-api-security",
    "owasp-wstg",
    "owasp-asvs",
    "stratus-red-team",
    "vulhub",
    "afrog-pocs",
}

SEMANTIC_CASES = [
    ("Laravel Ignition RCE CVE-2021-3129", {"nuclei-templates", "vulhub", "afrog-pocs"}),
    ("OWASP API BOLA broken object level authorization", {"owasp-wstg", "owasp-api-security", "owasp-cheat-sheets"}),
    ("Spring Boot Actuator unauthorized", {"afrog-pocs", "vulhub", "nuclei-templates"}),
    ("AWS IAM role backdoor stratus", {"stratus-red-team"}),
    ("WSTG authentication testing", {"owasp-wstg", "owasp-asvs", "owasp-cheat-sheets"}),
]

CASE_SLUGS = ["qiuqiufaka-cn", "2026-08-09-fafaapi-ctf"]


def _ok(name: str, detail: dict | str | None = None) -> dict:
    return {"stage": name, "status": "PASS", "detail": detail}


def _fail(name: str, detail: dict | str | None = None) -> dict:
    return {"stage": name, "status": "FAIL", "detail": detail}


def _warn(name: str, detail: dict | str | None = None) -> dict:
    return {"stage": name, "status": "WARN", "detail": detail}


def stage_unit() -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/knowledge", "-q", "--tb=line"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env={**dict(**{k: v for k, v in __import__("os").environ.items()}), "PYTHONPATH": str(ROOT / "src")},
    )
    if proc.returncode != 0:
        return _fail("unit_tests", {"stdout": proc.stdout[-1000:], "stderr": proc.stderr[-1000:]})
    return _ok("unit_tests", proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "ok")


def stage_health() -> dict:
    ensure_knowledge_env(ROOT)
    status = knowledge_env_status()
    with urllib.request.urlopen("http://127.0.0.1:6333/healthz", timeout=5) as response:
        qdrant = response.read().decode()
    with urllib.request.urlopen(
        "http://127.0.0.1:6333/collections/security_knowledge_qwen3_8b", timeout=5
    ) as response:
        payload = json.loads(response.read().decode())
    points = payload.get("result", {}).get("points_count", 0)
    detail = {
        "embedding_key_configured": status["embedding_key_configured"],
        "embedding_model": status["embedding_model"],
        "qdrant": qdrant,
        "qdrant_points": points,
    }
    if not status["embedding_key_configured"]:
        return _fail("health", detail)
    if points < 10000:
        return _fail("health", {**detail, "reason": "expected >=10000 points after full ingest"})
    return _ok("health", detail)


def stage_coverage() -> dict:
    specs = {item.source_id for item in load_registry(ROOT / "knowledge-sources" / "registry.json")}
    emb_counts: Counter[str] = Counter()
    for path in (ROOT / "data" / "knowledge" / "embeddings").glob("**/qwen3-embedding-8b.jsonl"):
        if path.stat().st_size == 0:
            continue
        source_id = path.relative_to(ROOT / "data" / "knowledge" / "embeddings").parts[0]
        emb_counts[source_id] += sum(1 for line in path.open(encoding="utf-8") if line.strip())
    cached = {
        spec
        for spec in specs
        if any((ROOT / "data" / "knowledge" / "sources" / spec).glob("*/source.json"))
    }
    missing_registry = sorted(EXPECTED_ACTIVE - specs)
    missing_embed = sorted(s for s in EXPECTED_ACTIVE if emb_counts.get(s, 0) == 0)
    detail = {
        "registry_count": len(specs),
        "cached": sorted(cached),
        "embedding_counts": dict(sorted(emb_counts.items())),
        "embedding_total": sum(emb_counts.values()),
        "missing_registry": missing_registry,
        "missing_embed": missing_embed,
    }
    if missing_registry or missing_embed:
        return _fail("coverage", detail)
    if sum(emb_counts.values()) < 15000:
        return _warn("coverage", {**detail, "reason": "total embeddings lower than expected ~18k"})
    return _ok("coverage", detail)


def stage_semantic() -> dict:
    ensure_knowledge_env(ROOT)
    results = []
    hard_fail = False
    for query, allowed_sources in SEMANTIC_CASES:
        hits = qdrant_search(query, limit=5, repo_root=ROOT, with_snippets=True)
        sources = {hit.get("source_id") for hit in hits}
        top = hits[0] if hits else {}
        has_snippet = any(bool(hit.get("snippet")) for hit in hits[:3])
        source_hit = bool(sources & allowed_sources)
        score_ok = float(top.get("score") or 0) >= 0.55
        row = {
            "query": query,
            "top_score": top.get("score"),
            "top_source": top.get("source_id"),
            "top_title": top.get("title"),
            "source_hit": source_hit,
            "score_ok": score_ok,
            "snippet": has_snippet,
        }
        if not hits or not source_hit or not score_ok:
            hard_fail = True
            row["status"] = "FAIL"
        elif not has_snippet:
            row["status"] = "WARN"
        else:
            row["status"] = "PASS"
        results.append(row)
    if hard_fail:
        return _fail("semantic_search", results)
    if any(row["status"] == "WARN" for row in results):
        return _warn("semantic_search", results)
    return _ok("semantic_search", results)


def stage_cases() -> dict:
    ensure_knowledge_env(ROOT)
    rows = []
    hard_fail = False
    for slug in CASE_SLUGS:
        case_dir = ROOT / "cases" / slug
        if not case_dir.is_dir():
            rows.append({"case": slug, "status": "FAIL", "reason": "missing"})
            hard_fail = True
            continue
        profile = build_case_profile(case_dir)
        query = profile.get("knowledge_query") or ""
        # Free-text operational blockers must not dominate retrieval query.
        blocker_leak = any(
            token in query
            for token in ("Hunter JS analyzer", "chrome_mcp_unavailable", "operator_pause", "burp_http2")
        )
        hits = qdrant_search(query, limit=5, repo_root=ROOT, with_snippets=True) if query.strip() else []
        row = {
            "case": slug,
            "stacks": profile.get("stacks"),
            "signals": profile.get("signals"),
            "interesting_parameters": profile.get("interesting_parameters"),
            "endpoints": len(profile.get("endpoints") or []),
            "query": query,
            "blocker_leak": blocker_leak,
            "hit_count": len(hits),
            "top": [
                {
                    "score": hit.get("score"),
                    "source_id": hit.get("source_id"),
                    "title": hit.get("title"),
                    "has_snippet": bool(hit.get("snippet")),
                }
                for hit in hits[:3]
            ],
        }
        if not query.strip() or blocker_leak or not hits:
            row["status"] = "FAIL"
            hard_fail = True
        elif not profile.get("stacks") and not profile.get("signals"):
            row["status"] = "FAIL"
            hard_fail = True
        else:
            row["status"] = "PASS"
        rows.append(row)
    if hard_fail:
        return _fail("case_recommend", rows)
    return _ok("case_recommend", rows)


def stage_gateway() -> dict:
    ensure_knowledge_env(ROOT)
    gateway = KnowledgeGateway(ROOT, ROOT / "cases" / CASE_SLUGS[0])
    caps = gateway.dispatch(QuerySpec(operation="capabilities", query="", limit=5))
    health = gateway.dispatch(QuerySpec(operation="health", query="", limit=5))
    recommend = gateway.dispatch(QuerySpec(operation="recommend", query="", limit=3))
    semantic = gateway.dispatch(
        QuerySpec(operation="semantic", query="Laravel Ignition RCE", limit=3)
    )
    detail = {
        "capabilities": caps.get("capabilities", {}).get("operations"),
        "health": health.get("status"),
        "recommend_backend": recommend.get("backend"),
        "recommend_hits": len(recommend.get("knowledge") or []),
        "semantic_backend": semantic.get("backend"),
        "semantic_hits": len(semantic.get("results") or []),
        "recommend_has_snippet": any(bool(item.get("snippet")) for item in (recommend.get("knowledge") or [])),
    }
    if health.get("status") != "ok":
        return _fail("gateway", detail)
    if not recommend.get("knowledge") or not semantic.get("results"):
        return _fail("gateway", detail)
    return _ok("gateway", detail)


def main() -> int:
    ensure_knowledge_env(ROOT)
    report = {
        "pipeline": "knowledge-e2e",
        "root": str(ROOT),
        "stages": [],
    }
    for stage in (
        stage_unit,
        stage_health,
        stage_coverage,
        stage_semantic,
        stage_cases,
        stage_gateway,
    ):
        result = stage()
        report["stages"].append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)

    failed = [item for item in report["stages"] if item["status"] == "FAIL"]
    warned = [item for item in report["stages"] if item["status"] == "WARN"]
    report["summary"] = {
        "passed": sum(1 for item in report["stages"] if item["status"] == "PASS"),
        "warned": len(warned),
        "failed": len(failed),
        "failed_stages": [item["stage"] for item in failed],
        "warned_stages": [item["stage"] for item in warned],
        "verdict": "FAIL" if failed else "PASS",
    }
    out = ROOT / "data" / "knowledge" / "e2e-pipeline-report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"summary": report["summary"], "report": str(out)}, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
