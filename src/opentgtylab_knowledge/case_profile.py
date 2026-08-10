"""Build a searchable profile from current Case observations and surface data.

This module only extracts retrieval terms for the external knowledge database.
It does not rank findings, choose exploits, or make operational decisions.
"""
from __future__ import annotations

import re
from typing import Any

from .read_only_sources import load_case
from .validation import redact_mapping

STACK_PATTERNS = {
    "spring-boot": r"spring[\s_-]*boot|springboot|whitelabel",
    "laravel": r"\blaravel\b|xsrf-token|stack_laravel|spatie|ignition",
    "django": r"\bdjango\b",
    "rails": r"\brails\b|ruby on rails",
    "express": r"express(?:\.js)?",
    "wordpress": r"wordpress|wp-content",
    "graphql": r"graphql|graphiql",
    "kubernetes": r"kubernetes|\bk8s\b|kubelet",
    "nginx": r"\bnginx\b",
    "vue": r"\bvue(?:js)?\b|stack_vue",
    "angular": r"\bangular\b",
    "layui": r"\blayui\b|layuiadmin",
    "cloudflare": r"cloudflare|cf-ray",
    "alibaba-cdn": r"alibaba[\s_-]*cloud|aliyun|waf_signal_alibaba",
    "jwt": r"\bjwt\b|bearer|authorization header",
}

SIGNAL_PATTERNS = {
    "server_side_url_fetch": r"url_fetch_input|server_side_fetch_error|webhook_url|import_url|image_proxy|pdf_url|\bssrf\b",
    "numeric_object_id": r"user[_-]?id|object[_-]?id|account[_-]?id|\buuid\b|\bidor\b|orderinfo|workorder",
    "file_upload": r"upload|attachment|avatar|multipart|webshell",
    "waf_block": r"\bwaf\b|cloudflare|cf-ray|access denied|rate.?limit|captcha|\b403\b|\b429\b|waf_signal",
    "authentication": r"\bjwt\b|bearer|oauth|oidc|saml|session|login|api.?key|validate.?key|auth",
    "rest_api": r"rest_api|api_endpoint|/api/|openapi|swagger|actuator",
    "javascript_surface": r"javascript_bundle|js_api|static_js|spa|xhr_fetch|inline_js",
    "deserialization": r"deserializ|pickle|ysoserial|java.?serial",
    "path_traversal": r"path.?traversal|lfi|local.?file|readfile",
    "template_injection": r"\bsti\b|template.?inject|jinja|freemarker|twig",
    "xss": r"\bxss\b|cross.?site.?script|dom.?sink",
    "sqli": r"\bsqli\b|sql.?inject|union.?select",
    "xxe": r"\bxxe\b|external.?entity",
    "rce": r"\brce\b|command.?inject|remote.?code|ognl|spel",
    "cors": r"\bcors\b|access-control-allow-origin",
    "open_redirect": r"open.?redirect|redirect_uri|next=|returnUrl",
    "actuator": r"actuator|heapdump|env\b|jolokia|management_port",
    "rate_limit": r"rate.?limit|\b429\b",
}

# Parameter names that usually matter for technique retrieval after recon.
INTERESTING_PARAM_RE = re.compile(
    r"^(?:url|uri|path|file|filepath|filename|callback|redirect|next|return|returnurl|"
    r"target|dest|destination|link|src|source|host|ip|id|"
    r"user_?id|order_?id|object_?id|token|key|querystr)$",
    re.I,
)

STACK_TOKEN_RE = re.compile(r"^stack[_-]([a-z0-9][a-z0-9_-]{1,40})$", re.I)
VULN_TOKEN_RE = re.compile(r"^vuln[_-]([a-z0-9][a-z0-9_-]{1,40})$", re.I)
WAF_TOKEN_RE = re.compile(r"^waf[_-]?(?:signal[_-])?([a-z0-9][a-z0-9_-]{1,40})$", re.I)


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [str(key) for key in value] + [item for value_item in value.values() for item in _strings(value_item)]
    if isinstance(value, list):
        return [item for value_item in value for item in _strings(value_item)]
    if isinstance(value, (int, float)):
        return [str(value)]
    return []


def _observation_tokens(sanitized: dict[str, Any]) -> list[str]:
    # Only structured observation bags — not free-form phase/status labels,
    # which produce false stack_* tokens (e.g. phase STACK_KB_ORIGIN).
    bags: list[Any] = []
    for key in ("observations", "observations_add", "capabilities", "capabilities_add"):
        value = sanitized.get(key)
        if value is not None:
            bags.append(value)
    tokens: list[str] = []
    for item in _strings(bags):
        text = item.strip()
        if not text:
            continue
        tokens.append(text)
        for part in re.split(r"[\s,;/|]+", text):
            part = part.strip()
            if part:
                tokens.append(part)
    return tokens


def _normalize_param_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _endpoint_profiles(surface: dict[str, Any]) -> list[dict[str, Any]]:
    endpoints = surface.get("endpoints", []) if isinstance(surface, dict) else []
    if isinstance(surface, dict) and isinstance(surface.get("xhr_fetch"), dict):
        xhr = surface["xhr_fetch"]
        endpoints = [
            {"path": path, "method": xhr.get("method", "GET")}
            for path in xhr.get("endpoints", [])
        ]
    endpoint_profiles: list[dict[str, Any]] = []
    for endpoint in endpoints if isinstance(endpoints, list) else []:
        if isinstance(endpoint, str):
            endpoint = {"path": endpoint, "method": "GET"}
        if not isinstance(endpoint, dict):
            continue
        path = str(endpoint.get("path", ""))
        parameters = endpoint.get("parameters", [])
        if isinstance(parameters, str):
            parameters = [item.strip() for item in parameters.split(",") if item.strip()]
        endpoint_profiles.append(
            {
                "method": str(endpoint.get("method", "GET")),
                "path": path,
                "parameters": [str(item) for item in parameters or []],
            }
        )

    parameter_map = surface.get("api_parameter_map", {}) if isinstance(surface, dict) else {}
    if isinstance(parameter_map, dict):
        normalized_map = {
            _normalize_param_key(str(key)): [str(item) for item in (value if isinstance(value, list) else [value])]
            for key, value in parameter_map.items()
        }
        for endpoint in endpoint_profiles:
            path = endpoint["path"]
            candidates = [
                _normalize_param_key(path.rsplit("/", 1)[-1]),
                _normalize_param_key(path),
                _normalize_param_key(path.replace("/", "_")),
            ]
            for candidate in candidates:
                if candidate in normalized_map:
                    endpoint["parameters"] = normalized_map[candidate]
                    break
            else:
                # Fall back: any map key contained in the path.
                for key, params in normalized_map.items():
                    if key and key in _normalize_param_key(path):
                        endpoint["parameters"] = params
                        break
    return endpoint_profiles


# Generic technique labels kept in knowledge_query; product codenames stay in stacks
# for the model but are optional for retrieval noise control.
GENERIC_SIGNAL_HINTS = {
    "idor": "numeric_object_id",
    "ssrf": "server_side_url_fetch",
    "upload": "file_upload",
    "webshell": "file_upload",
    "xss": "xss",
    "sql": "sqli",
    "rce": "rce",
    "ignition": "rce",
    "execute": "rce",
    "cors": "cors",
    "jwt": "authentication",
    "auth": "authentication",
    "actuator": "actuator",
    "lfi": "path_traversal",
    "traversal": "path_traversal",
    "ssti": "template_injection",
    "xxe": "xxe",
    "deserial": "deserialization",
}


def _token_derived_terms(tokens: list[str]) -> tuple[list[str], list[str]]:
    stacks: list[str] = []
    signals: list[str] = []
    for token in tokens:
        lower = token.lower()
        stack_match = STACK_TOKEN_RE.match(lower)
        if stack_match:
            stacks.append(stack_match.group(1).replace("_", "-"))
            continue
        vuln_match = VULN_TOKEN_RE.match(lower)
        if vuln_match:
            raw = vuln_match.group(1).replace("_", " ")
            # Keep the raw phrase for model visibility via signals list, and map
            # to stable technique labels for the semantic query.
            signals.append(raw)
            for needle, label in GENERIC_SIGNAL_HINTS.items():
                if needle in raw.replace("-", " "):
                    signals.append(label)
            continue
        waf_match = WAF_TOKEN_RE.match(lower)
        if waf_match and "waf" in lower:
            signals.append("waf_block")
            vendor = waf_match.group(1).replace("_", "-")
            if vendor not in {"block", "signal"}:
                stacks.append(vendor)
    return stacks, signals


def build_case_profile(case_dir) -> dict[str, Any]:
    state, source_kind, diagnostics = load_case(case_dir)
    sanitized = redact_mapping(state)
    tokens = _observation_tokens(sanitized if isinstance(sanitized, dict) else {})
    corpus = "\n".join(_strings(sanitized) + tokens).lower()
    stacks = sorted({name for name, pattern in STACK_PATTERNS.items() if re.search(pattern, corpus, re.I)})
    signals = sorted({name for name, pattern in SIGNAL_PATTERNS.items() if re.search(pattern, corpus, re.I)})
    token_stacks, token_signals = _token_derived_terms(tokens)
    stacks = sorted(set(stacks).union(token_stacks))
    signals = sorted(set(signals).union(token_signals))

    surface = sanitized.get("surface", {}) if isinstance(sanitized, dict) else {}
    endpoint_profiles = _endpoint_profiles(surface if isinstance(surface, dict) else {})

    interesting_params: list[str] = []
    for endpoint in endpoint_profiles:
        for param in endpoint.get("parameters", []):
            if INTERESTING_PARAM_RE.match(str(param)):
                interesting_params.append(str(param).lower())
    interesting_params = list(dict.fromkeys(interesting_params))

    blockers = sanitized.get("blockers", []) if isinstance(sanitized, dict) else []
    attempted = sanitized.get("attempted_hypotheses", []) if isinstance(sanitized, dict) else []
    # Keep blockers for the model, but do not dump free-text blockers into the
    # semantic query — they pollute retrieval with operational noise.
    # Prefer stable technique labels + known stacks + interesting params.
    # Product codenames from stack_* tokens stay in profile.stacks for the model
    # but are excluded from the semantic query to avoid diluting retrieval.
    known_stacks = [name for name in stacks if name in STACK_PATTERNS]
    stable_signals = [
        name
        for name in signals
        if name in SIGNAL_PATTERNS or name in GENERIC_SIGNAL_HINTS.values()
    ]
    query_terms = (known_stacks or stacks) + (stable_signals or signals) + interesting_params
    return {
        "case_slug": str(
            (sanitized.get("slug") if isinstance(sanitized, dict) else None)
            or (sanitized.get("case", {}) if isinstance(sanitized, dict) else {}).get("slug")
            or (sanitized.get("case_id") if isinstance(sanitized, dict) else None)
            or ""
        ),
        "source_kind": source_kind,
        "stacks": stacks,
        "signals": signals,
        "endpoints": endpoint_profiles,
        "interesting_parameters": interesting_params,
        "blockers": blockers if isinstance(blockers, list) else [],
        "attempted_hypotheses": attempted if isinstance(attempted, list) else [],
        "knowledge_query": " ".join(dict.fromkeys(term for term in query_terms if term)),
        "diagnostics": [item.code for item in diagnostics],
        "note": "Profile terms are retrieval hints only; the model owns prioritization and decisions.",
    }
