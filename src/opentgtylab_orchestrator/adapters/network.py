"""Scope-safe DNS and HTTP baseline adapters.

Adapters use injected resolver/client objects and retain compact metadata only.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlsplit


class AdapterError(ValueError):
    pass


class ScopeBlocked(AdapterError):
    pass


@dataclass(frozen=True)
class AdapterResult:
    status: str
    observations: tuple[dict[str, Any], ...] = ()
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"status": self.status, "observations": list(self.observations), **({"error": self.error} if self.error else {})}


_SENSITIVE_HEADERS = {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key", "api-key", "www-authenticate"}
_HEADER_ALLOWLIST = {"content-type", "content-length", "location", "server", "date", "etag", "last-modified", "cache-control", "vary", "allow", "content-encoding"}
_DNS_TYPES = ("A", "AAAA", "CNAME", "MX", "TXT", "NS")


def _scope(scope: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if not isinstance(scope, Mapping) or scope.get("target_allowed") is not True:
        raise ScopeBlocked("target is not explicitly allowed")
    return scope


def _allowed_host(host: str, scope: Mapping[str, Any]) -> bool:
    entries = scope.get("targets", scope.get("allowed_hosts", scope.get("hosts", ())))
    if isinstance(entries, str):
        entries = (entries,)
    host = host.rstrip(".").lower()
    for entry in entries or ():
        value = str(entry).lower().rstrip(".")
        if "://" in value:
            value = urlsplit(value).hostname or value
        if value.startswith("*.") and host.endswith(value[1:]) and host != value[2:]:
            return True
        if host == value:
            return True
        try:
            if ipaddress.ip_address(host) in ipaddress.ip_network(value, strict=False):
                return True
        except ValueError:
            pass
    return False


def _identity_allowed(identity: str | None, scope: Mapping[str, Any]) -> bool:
    allowed = scope.get("identities", scope.get("allowed_identities"))
    if allowed is None:
        return identity is None
    if isinstance(allowed, str):
        allowed = (allowed,)
    return identity is not None and identity in allowed


def _record(kind: str, name: str, value: Any, **extra: Any) -> dict[str, Any]:
    return {"kind": kind, "name": name, "value": value, **extra}


def _values(raw: Any) -> list[Any]:
    if raw is None:
        return []
    if isinstance(raw, (str, bytes)):
        return [raw.decode() if isinstance(raw, bytes) else raw]
    if isinstance(raw, Mapping):
        return [raw]
    try:
        return list(raw)
    except TypeError:
        return [raw]


class DNSBaselineAdapter:
    def __init__(self, resolver: Any = None):
        self.resolver = resolver

    def run(self, hostname: str, *, scope: Mapping[str, Any] | None = None, identity: str | None = None, record_types: tuple[str, ...] = _DNS_TYPES, timeout: float = 5.0) -> AdapterResult:
        scope = _scope(scope); host = hostname.rstrip(".").lower()
        if not host or not _allowed_host(host, scope) or not _identity_allowed(identity, scope):
            raise ScopeBlocked("DNS request is outside scope or identity")
        if self.resolver is None:
            return AdapterResult("unavailable", error="resolver unavailable")
        types = tuple(dict.fromkeys(t.upper() for t in record_types))
        if any(t not in _DNS_TYPES for t in types):
            raise AdapterError("unsupported DNS record type")
        observations = []
        try:
            for rtype in types:
                if hasattr(self.resolver, "resolve"):
                    try: raw = self.resolver.resolve(host, rtype, lifetime=timeout)
                    except TypeError: raw = self.resolver.resolve(host, rtype, timeout=timeout)
                elif callable(self.resolver): raw = self.resolver(host, rtype, timeout=timeout)
                else: raw = self.resolver.get((host, rtype), self.resolver.get(rtype))
                for value in _values(raw):
                    if isinstance(value, Mapping): value = dict(value); value.setdefault("name", host)
                    else: value = str(value).strip().strip('"')
                    observations.append(_record("dns", rtype, value, hostname=host))
        except TimeoutError:
            return AdapterResult("blocked", error="DNS timeout")
        except (OSError, RuntimeError) as exc:
            return AdapterResult("blocked", error=type(exc).__name__)
        return AdapterResult("ok", tuple(observations))


class HTTPBaselineAdapter:
    def __init__(self, client: Any = None, *, header_allowlist: set[str] | None = None):
        self.client = client; self.header_allowlist = header_allowlist or _HEADER_ALLOWLIST

    def run(self, url: str, *, scope: Mapping[str, Any] | None = None, method: str = "GET", identity: str | None = None, timeout: float = 10.0, max_redirects: int = 5) -> AdapterResult:
        scope = _scope(scope); parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise AdapterError("URL must be an http(s) URL without embedded credentials")
        method = method.upper(); methods = scope.get("methods", scope.get("allowed_methods", ("GET",)))
        if isinstance(methods, str): methods = (methods,)
        if method not in {str(m).upper() for m in methods} or not _allowed_host(parsed.hostname, scope) or not _identity_allowed(identity, scope):
            raise ScopeBlocked("HTTP request is outside scope, method, or identity")
        if self.client is None: return AdapterResult("unavailable", error="HTTP client unavailable")
        try: response = self._request(url, method, identity, timeout, max_redirects)
        except TimeoutError: return AdapterResult("blocked", error="HTTP timeout")
        except (OSError, RuntimeError) as exc: return AdapterResult("blocked", error=type(exc).__name__)
        status = int(self._get(response, "status", self._get(response, "status_code", 0)))
        headers = self._headers(self._get(response, "headers", {})); body = self._get(response, "body", self._get(response, "content", b""))
        if isinstance(body, str): body = body.encode()
        if not isinstance(body, (bytes, bytearray)): body = json.dumps(body, sort_keys=True, default=str).encode()
        chain = [self._redirect(item) for item in self._get(response, "redirect_chain", self._get(response, "history", []))]
        obs = _record("http", "response", {"url": url, "method": method, "status": status, "headers": headers, "redirect_chain": chain, "body_sha256": hashlib.sha256(body).hexdigest(), "body_size": len(body)}, identity=identity)
        return AdapterResult("ok", (obs,))

    def _request(self, url, method, identity, timeout, max_redirects):
        kwargs = {"method": method, "timeout": timeout, "max_redirects": max_redirects}
        if identity is not None: kwargs["identity"] = identity
        if hasattr(self.client, "request"):
            try: return self.client.request(url, **kwargs)
            except TypeError: return self.client.request(method, url, timeout=timeout, max_redirects=max_redirects)
        return self.client(url, **kwargs)

    @staticmethod
    def _get(value, key, default=None): return value.get(key, default) if isinstance(value, Mapping) else getattr(value, key, default)
    def _headers(self, headers): return {str(name).lower(): str(value) for name, value in headers.items() if str(name).lower() not in _SENSITIVE_HEADERS and str(name).lower() in self.header_allowlist}
    def _redirect(self, item):
        if isinstance(item, str): return {"url": item}
        return {key: self._get(item, key) for key in ("url", "status", "location") if self._get(item, key) is not None}
