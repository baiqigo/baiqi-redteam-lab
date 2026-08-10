"""Offline response taxonomy and comparison helpers for online target replay."""
from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import parse_qsl, urlsplit
from typing import Any

SENSITIVE = re.compile(r"authorization|cookie|set-cookie|token|secret|api[-_]?key|^key$", re.I)


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): "<redacted>" if SENSITIVE.search(str(k)) else _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def normalize_capture(record: dict[str, Any]) -> dict[str, Any]:
    """Normalize Burp/Chrome/HAR-like records without retaining secrets."""
    url = str(record.get("url") or record.get("request_url") or record.get("final_url") or "")
    parsed = urlsplit(url)
    query = {key: "<redacted>" if SENSITIVE.search(key) else value for key, value in parse_qsl(parsed.query, keep_blank_values=True)}
    headers = _redact(record.get("headers") or record.get("request_headers") or {})
    body = _redact(record.get("body", record.get("request_body", "")))
    return {
        "method": str(record.get("method") or "GET").upper(),
        "url": url,
        "host": parsed.hostname,
        "port": parsed.port,
        "path": parsed.path or "/",
        "query": query,
        "request_headers": headers,
        "request_body": body,
        "status": _status(record),
        "response_headers": _redact(record.get("response_headers") or {}),
        "content_type": str((record.get("response_headers") or {}).get("content-type", record.get("content_type", ""))),
        "body_length": len(_body_text(record)),
        "body_hash": hashlib.sha256(_body_text(record).encode()).hexdigest(),
        "timing_ms": record.get("elapsed_ms", record.get("timing_ms")),
        "broker_classification": record.get("classification") or record.get("broker_classification"),
        "evidence_ids": list(record.get("evidence_ids", [])),
    }


def _body_text(record: dict[str, Any]) -> str:
    body = record.get("body", record.get("body_fingerprint", ""))
    if isinstance(body, (dict, list)):
        return json.dumps(body, ensure_ascii=False, sort_keys=True)
    return str(body or "")


def _status(record: dict[str, Any]) -> int | None:
    value = record.get("status", record.get("status_code"))
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


    body = record.get("body", record.get("body_fingerprint", ""))
    if isinstance(body, (dict, list)):
        return str(body)
    return str(body or "")


def _status(record: dict[str, Any]) -> int | None:
    value = record.get("status", record.get("status_code"))
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def classify_response(record: dict[str, Any]) -> dict[str, Any]:
    """Classify a saved response without treating classification as a finding."""
    status = _status(record)
    headers = {str(k).lower(): str(v) for k, v in (record.get("headers") or {}).items()}
    text = _body_text(record).lower()
    location = str(record.get("location") or record.get("final_url") or "")
    signals: list[str] = []
    response_class = "unknown"
    if status in {429, 503} or any(x in text for x in ("too many", "rate limit", "请求过于频繁", "retry-after")):
        response_class = "rate_limit"
        signals.append("cooling_or_rate_limit")
    elif status in {401, 403} or any(x in text for x in ("unauthorized", "forbidden", "登录", "未授权", "key不存在", "expired")):
        response_class = "auth_boundary"
        signals.append("auth_boundary")
    elif status in {301, 302, 303, 307, 308} or "location" in headers:
        response_class = "redirect"
        signals.append("redirect")
        if re.search(r"fofa\.html|login|auth|signin", location, re.I):
            signals.append("redirect_to_shell_or_auth")
    elif "whitelabel error page" in text or "spring boot" in text:
        response_class = "framework_error"
        signals.extend(["springboot_marker", "framework_error"])
    elif any(x in text for x in ("captcha", "verify you are human", "challenge")):
        response_class = "challenge"
        signals.append("operator_or_browser_challenge")
    elif "application/json" in headers.get("content-type", "") or isinstance(record.get("body"), dict):
        response_class = "json_api"
        signals.append("structured_json")
    elif "text/html" in headers.get("content-type", "") or "<html" in text:
        response_class = "html"
        signals.append("html_document")
    if "nginx" in headers.get("server", "").lower():
        signals.append("nginx_layer")
    if any(x in text for x in ("waf", "access denied", "security policy", "blocked")):
        signals.append("waf_or_edge_block")
    if not signals:
        signals.append("unclassified_response")
    return {
        "response_class": response_class,
        "status": status,
        "signals": sorted(set(signals)),
        "body_fingerprint": hashlib.sha256(_body_text(record).encode()).hexdigest()[:16],
        "location": location or None,
    }


def compare_responses(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    left = classify_response(before)
    right = classify_response(after)
    before_capture = normalize_capture(before)
    after_capture = normalize_capture(after)
    changed = [key for key in ("response_class", "status", "location", "body_fingerprint") if left.get(key) != right.get(key)]
    if before_capture["response_headers"] != after_capture["response_headers"]:
        changed.append("response_headers")
    return {
        "changed": bool(changed),
        "changed_fields": sorted(set(changed)),
        "before": left,
        "after": right,
        "before_capture": before_capture,
        "after_capture": after_capture,
        "oracle": "INCONCLUSIVE" if any(x in right["signals"] for x in ("cooling_or_rate_limit", "waf_or_edge_block", "operator_or_browser_challenge")) else ("PROVEN_CANDIDATE" if changed else "DISPROVEN"),
        "information_quality": "blocked" if "cooling_or_rate_limit" in right["signals"] else ("useful" if changed else "none"),
    }
