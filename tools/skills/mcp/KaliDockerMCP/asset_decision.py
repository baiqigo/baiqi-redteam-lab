"""Deterministic asset ownership triage and next-action planning.

This module is deliberately offline: it consumes recon exports and produces a
reviewable decision envelope. It does not resolve DNS, fetch URLs, or launch
scanners. Those actions remain in Hunter/Kali and must be gated by scope and
authorization first.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit

SCHEMA_VERSION = "1.0"
OWNERSHIP_CLASSES = (
    "confirmed",
    "unverified",
    "third_party",
    "brand_collision",
    "soft_404",
    "stale",
    "out_of_scope",
)
PRIORITIES = ("critical", "high", "medium", "low", "defer")
_HIGH_VALUE_TERMS = {
    "admin": 8,
    "api": 8,
    "graphql": 8,
    "swagger": 7,
    "openapi": 7,
    "actuator": 8,
    "debug": 7,
    "staging": 5,
    "dev": 4,
    "internal": 6,
    "vpn": 7,
    "jenkins": 8,
    "gitlab": 7,
    "docker": 6,
    "kibana": 7,
    "grafana": 6,
    "prometheus": 6,
    "sso": 6,
    "oauth": 5,
}


def _as_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "y", "on", "confirmed", "owned", "in"}:
            return True
        if normalized in {"0", "false", "no", "n", "off", "out", "excluded"}:
            return False
    return None


def _first(record: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = record.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def normalize_host(value: Any) -> str:
    """Return a stable lower-case host/IP representation."""
    text = str(value or "").strip()
    if not text:
        return ""
    candidate = text if "://" in text else f"//{text}"
    try:
        parsed = urlsplit(candidate)
        host = parsed.hostname or parsed.path.split("/", 1)[0]
    except ValueError:
        host = text.split("/", 1)[0]
    host = host.strip().strip("[]").rstrip(".").lower()
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    return host


def normalize_asset(value: Any) -> str:
    """Normalize a URL while preserving a meaningful path/query when present."""
    text = str(value or "").strip()
    if not text:
        return ""
    if "://" not in text:
        return normalize_host(text)
    try:
        parsed = urlsplit(text)
        host = normalize_host(parsed.hostname or "")
        if not host:
            return text.lower().rstrip("/")
        port = f":{parsed.port}" if parsed.port else ""
        scheme = parsed.scheme.lower()
        path = parsed.path or "/"
        result = f"{scheme}://{host}{port}{path}"
        if parsed.query:
            result += f"?{parsed.query}"
        return result.rstrip("/") if path == "/" and not parsed.query else result
    except ValueError:
        return text.lower().rstrip("/")


def _host_matches(host: str, domain: str) -> bool:
    domain = normalize_host(domain).lstrip(".")
    return bool(host and domain and (host == domain or host.endswith("." + domain)))


def _as_list(value: Any) -> list[Any]:
    if value in (None, ""):
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, (tuple, set)):
        return list(value)
    return [value]


def _unique_strings(values: Iterable[Any]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = str(value).strip()
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _explicit_ownership(record: dict[str, Any]) -> str | None:
    value = _first(record, "ownership", "ownership_class", "asset_class", "classification")
    if value is None:
        return None
    normalized = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "owned": "confirmed",
        "in_scope": "confirmed",
        "verified": "confirmed",
        "thirdparty": "third_party",
        "third_party_asset": "third_party",
        "collision": "brand_collision",
        "typosquat": "brand_collision",
        "brand_collision": "brand_collision",
        "soft404": "soft_404",
        "soft_404": "soft_404",
        "stale_asset": "stale",
        "excluded": "out_of_scope",
        "out": "out_of_scope",
    }
    normalized = aliases.get(normalized, normalized)
    return normalized if normalized in OWNERSHIP_CLASSES else None


def _infer_ownership(record: dict[str, Any], host: str, owned_domains: list[str]) -> tuple[str, str]:
    scope = _first(record, "scope", "in_scope", "scoped")
    if _as_bool(scope) is False or str(scope or "").strip().lower() in {"out", "excluded", "out_of_scope"}:
        return "out_of_scope", "explicit scope exclusion"

    explicit = _explicit_ownership(record)
    if explicit:
        return explicit, "explicit ownership/classification field"

    for key in ("brand_collision", "collision", "typosquat"):
        if _as_bool(record.get(key)) is True:
            return "brand_collision", f"{key}=true"
    if _as_bool(_first(record, "third_party", "thirdparty", "external_provider")) is True:
        return "third_party", "third-party marker"
    if _as_bool(_first(record, "soft_404", "soft404", "catch_all")) is True:
        return "soft_404", "soft-404/catch-all marker"
    soft_score = _first(record, "soft_404_score", "soft404_score")
    try:
        if soft_score is not None and float(soft_score) >= 0.9:
            return "soft_404", "soft-404 score >= 0.9"
    except (TypeError, ValueError):
        pass
    if _as_bool(_first(record, "stale", "expired", "decommissioned")) is True:
        return "stale", "stale/decommissioned marker"

    if _as_bool(_first(record, "owned", "verified", "ownership_verified")) is True:
        return "confirmed", "explicit verified/owned marker"
    if any(_host_matches(host, domain) for domain in owned_domains):
        return "confirmed", "matches supplied owned domain set"
    return "unverified", "no ownership proof in input"


def _status(record: dict[str, Any]) -> int | None:
    value = _first(record, "status", "status_code", "http_status", "code")
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _live(record: dict[str, Any], status: int | None) -> bool | None:
    value = _first(record, "live", "alive", "reachable", "http_live")
    parsed = _as_bool(value)
    if parsed is not None:
        return parsed
    return 200 <= status < 600 if status is not None else None


def _port_values(record: dict[str, Any]) -> list[int | str]:
    values = _as_list(_first(record, "ports", "port", "open_ports"))
    result: list[int | str] = []
    for value in values:
        if isinstance(value, dict):
            value = _first(value, "port", "number")
        try:
            number = int(value)
            if number > 0 and number not in result:
                result.append(number)
        except (TypeError, ValueError):
            text = str(value).strip()
            if text and text not in result:
                result.append(text)
    return result


def _technology_values(record: dict[str, Any]) -> list[str]:
    values = _as_list(_first(record, "technology", "technologies", "tech", "fingerprints", "tags"))
    result: list[str] = []
    for value in values:
        if isinstance(value, dict):
            value = _first(value, "name", "technology", "product")
        result.extend(str(value).strip() for value in _as_list(value) if str(value).strip())
    return _unique_strings(result)


def _source_values(record: dict[str, Any]) -> list[str]:
    return _unique_strings(_as_list(_first(record, "source", "sources", "collector", "collectors")))


def _asset_key(asset: str, host: str) -> str:
    if asset.startswith(("http://", "https://")):
        try:
            parsed = urlsplit(asset)
            if (parsed.path or "/") == "/" and not parsed.query:
                return host or asset
        except ValueError:
            pass
    return asset or host


def _merge_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    merged = dict(records[0])
    for record in records[1:]:
        for key, value in record.items():
            if key not in merged or merged[key] in (None, "", [], {}):
                merged[key] = value
    merged["source"] = _unique_strings(v for record in records for v in _source_values(record))
    merged["technology"] = _unique_strings(v for record in records for v in _technology_values(record))
    merged["ports"] = _unique_strings(v for record in records for v in _port_values(record))
    return merged


def _risk_score(technology: list[str], asset: str, record: dict[str, Any]) -> int:
    corpus = " ".join([asset, *technology, *[str(v) for v in _as_list(record.get("title"))]]).lower()
    return min(30, sum(weight for term, weight in _HIGH_VALUE_TERMS.items() if term in corpus))


def _score(ownership: str, live: bool | None, status: int | None, ports: list[int | str], technology: list[str], sources: list[str], asset: str, record: dict[str, Any], mode: str) -> int:
    base = {
        "confirmed": 100,
        "unverified": 48 if mode == "conservative" else 58,
        "third_party": 18,
        "brand_collision": 4,
        "soft_404": 8,
        "stale": 20,
        "out_of_scope": 0,
    }[ownership]
    score = base
    if live is True:
        score += 20
    elif live is False:
        score -= 12
    if status is not None:
        if 200 <= status < 300:
            score += 10
        elif 300 <= status < 400:
            score += 5
        elif status in {401, 403}:
            score += 12
        elif status >= 500:
            score += 3
    score += min(15, len(ports) * 3)
    score += _risk_score(technology, asset, record)
    score += min(10, len(sources) * 2)
    if _as_bool(_first(record, "tls", "https", "certificate")) is True:
        score += 3
    if mode == "conservative" and ownership != "confirmed":
        score = min(score, 69)
    return max(0, min(150, score))


def _priority(ownership: str, score: int, live: bool | None) -> str:
    if ownership == "out_of_scope":
        return "defer"
    if ownership in {"brand_collision", "third_party", "soft_404"}:
        return "defer" if ownership != "soft_404" else "low"
    if ownership == "stale":
        return "low"
    if ownership == "unverified":
        return "medium" if live else "low"
    if score >= 125:
        return "critical"
    if score >= 100:
        return "high"
    if score >= 75:
        return "medium"
    return "low"


def _action(action: str, asset: str, priority: str, reason: str, tool_hint: list[str], evidence: list[str] | None = None) -> dict[str, Any]:
    return {
        "action": action,
        "asset": asset,
        "priority": priority,
        "reason": reason,
        "tool_hint": tool_hint,
        "evidence": evidence or [],
    }


def _next_actions(item: dict[str, Any]) -> list[dict[str, Any]]:
    asset = item["asset"]
    ownership = item["ownership"]
    live = item["live"]
    priority = item["priority"]
    actions: list[dict[str, Any]] = []
    if ownership == "out_of_scope":
        return [_action("exclude_from_active_testing", asset, "defer", "asset is explicitly outside scope", ["hunter_scope_check"])]
    if ownership == "brand_collision":
        return [_action("quarantine_collision", asset, "defer", "name/keyword collision lacks target ownership proof", ["recon_scope_triage"])]
    if ownership == "third_party":
        return [_action("document_third_party_dependency", asset, "defer", "third-party ownership marker requires contract/scope confirmation", ["hunter_scope_check"])]
    if ownership == "soft_404":
        return [_action("verify_soft_404_with_control", asset, "low", "response was marked as catch-all/soft-404", ["curl_fetch", "httpx_probe"], ["compare random control path"])]
    if ownership == "stale":
        return [_action("revalidate_stale_asset", asset, "low", "asset is marked stale/decommissioned", ["dnsx_resolve", "httpx_probe"])]
    if ownership == "unverified":
        actions.append(_action("verify_ownership", asset, "medium", "asset is not tied to an owned domain or proof field", ["hunter_scope_check", "whois_lookup", "dig_query"]))
        if live is True:
            actions.append(_action("passive_fingerprint_only", asset, "low", "avoid active testing until ownership is confirmed", ["httpx_probe", "whatweb_fingerprint"]))
        return actions

    if live is not True:
        actions.append(_action("verify_dns_http", asset, "medium", "confirmed ownership but liveness is unknown or negative", ["dnsx_resolve", "httpx_probe"]))
        return actions
    if not item["ports"]:
        actions.append(_action("enrich_ports", asset, priority, "live confirmed asset has no port inventory", ["naabu_scan", "nmap_scan"]))
    if not item["technology"]:
        actions.append(_action("fingerprint_http", asset, priority, "live asset lacks technology evidence", ["whatweb_fingerprint", "httpx_probe"]))
    if any(term in " ".join(item["technology"]).lower() or term in asset.lower() for term in ("api", "graphql", "swagger", "openapi")):
        actions.append(_action("discover_parameters_and_api_surface", asset, "high" if priority in {"critical", "high"} else "medium", "API/GraphQL/OpenAPI signal present", ["arjun_params", "katana_crawl", "hunter_surface_discover"]))
    else:
        actions.append(_action("crawl_and_build_url_surface", asset, priority, "confirmed live web asset is ready for bounded surface discovery", ["katana_crawl", "gau_urls", "hunter_surface_discover"]))
    if item["ports"] and any(str(port) in {"22", "3389", "5900", "6379", "9200", "27017"} for port in item["ports"]):
        actions.append(_action("review_exposed_service", asset, "high", "sensitive service port is exposed", ["nmap_scan", "hunter_broker_state"]))
    return actions


def _canonical_item(records: list[dict[str, Any]], owned_domains: list[str], mode: str) -> dict[str, Any]:
    record = _merge_records(records)
    raw_asset = _first(record, "asset", "url", "host", "hostname", "domain", "ip", "target")
    asset = normalize_asset(raw_asset)
    host = normalize_host(raw_asset)
    ownership, ownership_reason = _infer_ownership(record, host, owned_domains)
    status = _status(record)
    live = _live(record, status)
    ports = _port_values(record)
    technology = _technology_values(record)
    sources = _source_values(record)
    score = _score(ownership, live, status, ports, technology, sources, asset, record, mode)
    item = {
        "asset": asset or host or str(raw_asset or "").strip(),
        "host": host,
        "asset_type": str(_first(record, "type", "asset_type") or ("url" if "://" in str(raw_asset or "") else "hostname")),
        "ownership": ownership,
        "ownership_reason": ownership_reason,
        "live": live,
        "status": status,
        "ports": ports,
        "technology": technology,
        "sources": sources,
        "score": score,
        "priority": _priority(ownership, score, live),
        "evidence": _unique_strings(_as_list(_first(record, "evidence", "evidence_urls", "proof"))),
        "record_count": len(records),
    }
    item["next_actions"] = _next_actions(item)
    return item


def _parse_input_text(text: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        records: list[dict[str, Any]] = []
        for line_number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSONL at line {line_number}: {exc.msg}") from exc
            if not isinstance(value, dict):
                raise ValueError(f"JSONL line {line_number} must be an object")
            records.append(value)
        return records
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict) and isinstance(data.get("assets"), list):
        records = data["assets"]
    elif isinstance(data, dict) and isinstance(data.get("results"), list):
        records = data["results"]
    elif isinstance(data, dict):
        records = [data]
    else:
        raise ValueError("input must be a JSON object, an assets/results list, or JSONL objects")
    if not all(isinstance(item, dict) for item in records):
        raise ValueError("each asset record must be a JSON object")
    return records


def decide_assets(records: list[dict[str, Any]], owned_domains: Iterable[str] | None = None, mode: str = "balanced") -> dict[str, Any]:
    """Normalize, de-duplicate, classify, score, and plan next actions."""
    if mode not in {"balanced", "conservative", "aggressive"}:
        raise ValueError("mode must be balanced, conservative, or aggressive")
    domains = _unique_strings(normalize_host(value) for value in (owned_domains or []) if normalize_host(value))
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    empty_records: list[dict[str, Any]] = []
    for record in records:
        raw_asset = _first(record, "asset", "url", "host", "hostname", "domain", "ip", "target")
        asset = normalize_asset(raw_asset)
        host = normalize_host(raw_asset)
        key = _asset_key(asset, host)
        if key:
            groups[key].append(record)
        else:
            empty_records.append(record)
    ranked = [_canonical_item(group, domains, mode) for group in groups.values()]
    ranked.sort(key=lambda item: (-item["score"], item["asset"]))
    next_actions = [action for item in ranked for action in item["next_actions"]]
    action_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "defer": 4}
    next_actions.sort(key=lambda item: (action_order[item["priority"]], item["asset"], item["action"]))
    ownership_counts = Counter(item["ownership"] for item in ranked)
    priority_counts = Counter(item["priority"] for item in ranked)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "owned_domains": domains,
        "summary": {
            "input_records": len(records),
            "unique_assets": len(ranked),
            "empty_records": len(empty_records),
            "deduplicated_records": max(0, len(records) - len(ranked)),
            "by_ownership": dict(sorted(ownership_counts.items())),
            "by_priority": {priority: priority_counts.get(priority, 0) for priority in PRIORITIES},
        },
        "ranked_assets": ranked,
        "next_actions": next_actions,
        "warnings": ["records without an asset/host/url were ignored"] if empty_records else [],
    }


def decide_text(text: str, owned_domains: Iterable[str] | None = None, mode: str = "balanced") -> dict[str, Any]:
    return decide_assets(_parse_input_text(text), owned_domains=owned_domains, mode=mode)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline asset ownership triage and next-action planner")
    parser.add_argument("--input", "-i", default="-", help="JSON/JSONL file, or - for stdin")
    parser.add_argument("--output", "-o", default="-", help="output JSON file, or - for stdout")
    parser.add_argument("--owned-domain", action="append", default=[], help="owned apex/domain; repeatable")
    parser.add_argument("--mode", choices=("balanced", "conservative", "aggressive"), default="balanced")
    parser.add_argument("--pretty", action="store_true", help="pretty-print output JSON")
    args = parser.parse_args(argv)
    try:
        text = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        result = decide_text(text, owned_domains=args.owned_domain, mode=args.mode)
        rendered = json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None, sort_keys=False) + "\n"
        if args.output == "-":
            sys.stdout.write(rendered)
        else:
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8")
        return 0
    except (OSError, ValueError) as exc:
        print(f"asset_decision: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
